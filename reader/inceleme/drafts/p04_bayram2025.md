## Why word boundaries matter
[P5] In Turkish, the stem in kitap changes its final consonant in kitabı.
[P5] Tokenizers that treat these variants as unrelated can miss their shared structure.
## A hybrid tokenizer
[P1] TurkishTokenizer combines dictionary-based segmentation, normalization of sound variants, and a fallback for unfamiliar words.
[P64] For example, it splits kitaplarımızdan into kitap, lar, ımız and dan.
[P43] A separate marker preserves capitalization while letting Kitap and kitap share a root embedding.
## Measurements
[P7] The authors evaluate linguistic alignment on TR-MMLU and compare four matched models on downstream tasks.
[P234,P74,P7] On TR-MMLU they report 90.29% for lexical and morphemic coverage and 85.80% for alignment with unambiguous boundaries.
[P234] In the random initialization experiment, the reported Pearson correlation on STSb-TR is 51.44% for TurkishTokenizer and 43.01% for Tabi.
## Costs and limits
[P63] The gain in morphological detail comes with longer sequences, about 1.5 times as many tokens per word as the comparison tokenizers.
[P59,P60,P58] The table reports 2.91 tokens per word for TurkishTokenizer and 1.99 for Tabi.
[P55] The decoder reconstructed 99.48% of the 66,547 tested words exactly.
[P231] Applying the approach to another language would require suitable lexical resources, normalization rules and evaluation data.
