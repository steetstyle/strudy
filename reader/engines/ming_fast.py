"""Speed-up for Ming-3.0-tts on Windows: run the flow-matching head as a CUDA graph.

Per audio patch Ming runs its DiT 10 times (one per flow step) with identical tensor shapes.
On Windows the many small kernels are launch-bound (GPU ~25% busy), so replaying the whole
10-step loop as one captured CUDA graph removes most of that overhead. The random draws are
made exactly as in FlowLoss.sample, so outputs match the eager path.
"""
from __future__ import annotations

import torch


class GraphedFlowSample:
    def __init__(self, flow):
        self.flow = flow
        self.cache = {}

    def _capture(self, key, z, latent_history, noise, sde, kw):
        static = {"z": z.clone(), "h": latent_history.clone(), "n": noise.clone(), "s": sde.clone()}

        def run():
            return self.flow.cfm.sample(noise=static["n"], c=static["z"], latent_history=static["h"],
                                        sde_noise=static["s"], **kw)

        stream = torch.cuda.Stream()
        stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream):
            for _ in range(3):
                run()
        torch.cuda.current_stream().wait_stream(stream)
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph):
            out = run()
        self.cache[key] = (graph, static, out)

    def __call__(self, z, latent_history, cfg=1.0, patch_size=1, sigma=0.25, temperature=0, steps=10):
        f = self.flow
        noise = torch.randn((z.shape[0], patch_size, f.z_channels), device=z.device, dtype=z.dtype)
        sde = torch.randn((steps, *noise.shape), device=z.device, dtype=z.dtype)
        kw = dict(cfg_scale=cfg, patch_size=patch_size, sigma=sigma, temperature=temperature)
        key = (tuple(z.shape), tuple(latent_history.shape), z.dtype, latent_history.dtype,
               cfg, patch_size, sigma, temperature, steps, torch.is_autocast_enabled())
        if key not in self.cache:
            rng = torch.cuda.get_rng_state()
            self._capture(key, z, latent_history, noise, sde, kw)
            torch.cuda.set_rng_state(rng)
        graph, static, out = self.cache[key]
        static["z"].copy_(z); static["h"].copy_(latent_history)
        static["n"].copy_(noise); static["s"].copy_(sde)
        graph.replay()
        return out.clone()


def _cache_timesteps():
    """CFM builds its timestep tensor from a Python list on every call (a host-to-device copy,
    which is not allowed while capturing). Cache it per (n, device, dtype)."""
    import fm.CFM as cfm_mod
    orig = cfm_mod.get_epss_timesteps
    if getattr(orig, "_cached", False):
        return
    memo = {}

    def cached(n, device, dtype):
        k = (n, str(device), dtype)
        if k not in memo:
            memo[k] = orig(n, device=device, dtype=dtype)
        return memo[k]

    cached._cached = True
    cfm_mod.get_epss_timesteps = cached


def patch(ming_tts) -> int:
    """Replace every FlowLoss.sample inside the loaded model; returns how many were patched."""
    _cache_timesteps()
    n = 0
    for mod in ming_tts.model.modules():
        if type(mod).__name__ == "FlowLoss":
            mod.sample = GraphedFlowSample(mod)
            n += 1
    return n
