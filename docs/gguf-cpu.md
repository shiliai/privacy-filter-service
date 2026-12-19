# Optional CPU backend

Run `bash install/build-gguf.sh` on the target CPU (Linux, git, CMake 3.21+,
GCC with OpenMP). This builds the pinned privacy-filter.cpp and ggml submodule
into a standalone library under `~/.local/share/privacy-filter`.
Download [Q8 weights](https://huggingface.co/LocalAI-io/privacy-filter-GGUF/resolve/main/privacy-filter-q8.gguf)
as q8.gguf there. Check the output of `sha256sum q8.gguf` against the
[published LFS SHA256](https://huggingface.co/LocalAI-io/privacy-filter-GGUF/blob/main/privacy-filter-q8.gguf)
before use.

Back up config.toml, then set these service fields with actual absolute paths:

```toml
[service]
device = "cpu"
decode_backend = "gguf_cpu"
decode_mode = "viterbi"
output_mode = "typed"
gguf_threads = 8
gguf_library = "/absolute/path/libpf.so"
model_path = "/absolute/path/q8.gguf"
```

Restart the user service and check /model-info and a synthetic /redact request.
Run `bash install/install-hooks.sh` for size-aware timeouts (5 seconds plus
one second per 2048 JSON characters unless explicitly overridden).
The native model stitches overlapping windows; quantization and decoding can
change detections. Test representative inputs. To revert, restore the original
config and restart the service after reserving GPU memory.
