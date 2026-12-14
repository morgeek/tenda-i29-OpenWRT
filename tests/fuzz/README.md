# i29 fuzz harnesses

These harnesses target parser helpers with libFuzzer. They require clang and ASan/UBSan.

```sh
clang -DI29PROD_UNIT_TEST -Isrc/i29prod/test_stubs \
  -fsanitize=fuzzer,address,undefined tests/fuzz/i29prod_fuzz.c \
  src/i29prod/i29prod.c -o i29prod-fuzz
./i29prod-fuzz tests/fuzz/seeds/i29prod -runs=300000

clang -DI29ACME_UNIT_TEST \
  -fsanitize=fuzzer,address,undefined tests/fuzz/i29acme_fuzz.c \
  src/acme/i29acme.c -o i29acme-fuzz
./i29acme-fuzz tests/fuzz/seeds/i29acme -runs=300000
```
