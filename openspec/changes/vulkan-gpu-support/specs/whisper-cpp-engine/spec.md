# Delta for whisper-cpp-engine

Build-layer requirements enabling GPU acceleration. Engine API (`whisper_cpp_engine.py`) is unchanged — all changes target the build pipeline only.

## ADDED Requirements

### Requirement: Vulkan Build

The pywhispercpp package MUST be built from source with `GGML_VULKAN=1` passed to CMake via environment variable or direct `-D` flag. The build MUST use `CMAKE_GENERATOR=Ninja` to avoid MSBuild path-length issues.

- GIVEN a VS Developer Command Prompt with MSVC, CMake, Ninja, and Vulkan SDK on PATH
- WHEN pip installs pywhispercpp with `GGML_VULKAN=1`
- THEN the build compiles with Vulkan backend enabled
- AND the installed package produces GPU-accelerated inference

- GIVEN a pip temp directory with deep nesting exceeding 260 characters
- WHEN Ninja resolves the build tree
- THEN the build succeeds because Ninja uses flat intermediate paths

### Requirement: Build Environment

Vulkan builds MUST execute from a VS Developer Command Prompt (`x64 Native Tools Command Prompt`). The `cl.exe` compiler MUST be reachable on PATH. Builds attempted from a non-VS shell MAY fail with MSVC-not-found errors.

- GIVEN a VS Developer Command Prompt with `cl.exe` on PATH
- WHEN `pip install pywhispercpp` is invoked
- THEN the CMake sub-build locates MSVC as the default compiler
- AND `GGML_VULKAN=1` is honored by the ggml submodule

- GIVEN a standard PowerShell or CMD prompt without VS environment loaded
- WHEN pip triggers the CMake sub-build
- THEN the build MAY fail because MSVC toolchain is not found
- AND the user MUST retry from a VS Developer Command Prompt
