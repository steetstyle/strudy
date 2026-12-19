(()=>{
  const display=matchMedia("(prefers-color-scheme: dark)");
  function updateMode(){
    let preferred;
    try{preferred=JSON.parse(localStorage.getItem("strudy:mode"))}catch{}
    document.documentElement.dataset.mode=preferred|| (display.matches?"dark":"light");
  }
  display.addEventListener("change",updateMode);
  window.addEventListener("storage",updateMode);
  window.addEventListener("pageshow",updateMode);
  updateMode();
})();
