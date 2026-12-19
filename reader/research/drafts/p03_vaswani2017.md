## Overview
[P1,P100] This paper introduces the Transformer, a new neural network architecture for sequence transduction that replaces recurrence and convolution entirely with multi-headed self-attention mechanisms.
[P101] The authors demonstrate that the Transformer achieves state-of-the-art results on machine translation tasks while requiring significantly less training time than previous approaches.
## 1 Introduction
[P2,P3] Recurrent neural networks have long dominated sequence modeling tasks but their inherently sequential computation prevents parallelization within training examples.
[P4] Attention mechanisms had previously been used alongside recurrent networks rather than as a standalone approach.
[P5] The authors propose the Transformer as an architecture that relies solely on attention to draw global dependencies between input and output, enabling significantly more parallelization and achieving competitive results after training for as little as twelve hours on eight GPUs.
## 2 Background
[P6] Prior work such as ByteNet and ConvS2S used convolutional networks to reduce sequential computation, but the number of operations needed to relate distant positions still grows with distance.
[P7] Self-attention, also called intra-attention, relates different positions of a single sequence to compute a representation.
[P9] The Transformer is presented as the first transduction model relying entirely on self-attention without sequence-aligned recurrent networks or convolution.
## 3 Model Architecture
[P11] The Transformer follows an encoder-decoder structure.
[P13] The encoder consists of six identical layers, each containing a multi-head self-attention sub-layer and a position-wise feed-forward network, with residual connections and layer normalization around each sub-layer.
[P14] The decoder also has six layers but adds a third sub-layer performing attention over the encoder output, and masks the self-attention to prevent attending to future positions.
[P17,P19] Scaled Dot-Product Attention divides query-key dot products by the square root of the key dimension.
[P19] Softmax then gives the weights for the values.
[P29,P34] Multi-head attention runs eight parallel attention heads with reduced dimensionality, allowing the model to attend to information from different representation subspaces simultaneously.
[P45,P46] Positional encodings using sine and cosine functions of different frequencies are added to the input embeddings to provide information about token order.
## 4 Why Self-Attention
[P52,P53,P54] The authors compare self-attention to recurrent and convolutional layers along three dimensions: computational complexity per layer, parallelizable computation, and path length between long-range dependencies.
[P55] A self-attention layer connects all positions with a constant number of sequential operations, whereas a recurrent layer requires operations proportional to sequence length.
[P57] Self-attention layers are faster than recurrent layers when sequence length is smaller than the representation dimension, which is typical for sentence-level machine translation.
## 5 Training
[P62] Models were trained on eight NVIDIA P100 GPUs.
[P62] The base model trained for 100,000 steps over approximately twelve hours, while the big model trained for 300,000 steps.
[P63,P65] The Adam optimizer was used with a learning rate that increases linearly during a warmup phase of 4,000 steps and then decreases proportionally to the inverse square root of the step number.
[P66,P80,P81] Three types of regularization were employed during training, including residual dropout with rate 0.1 and label smoothing with value 0.1.
## 6 Results
[P82] On WMT 2014 English-to-German, the big Transformer scored 28.4 BLEU, beating earlier systems by over two points.
[P85,P1,P79] For English-to-French, the abstract and Table 2 report 41.8 BLEU, but the results paragraph reports 41.0.
[P96,P97] The model also generalizes well to English constituency parsing, performing surprisingly well despite minimal task-specific tuning.
## 7 Conclusion
[P100] The Transformer is the first sequence transduction model based entirely on attention, replacing recurrent layers with multi-headed self-attention.
[P101] It trains significantly faster than recurrent or convolutional architectures and establishes new state-of-the-art results on both translation tasks.
[P102] The authors plan to extend the model to other modalities and investigate local, restricted attention for handling larger inputs.