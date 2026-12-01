# SPDX-License-Identifier: MIT
# TENCHU: SHADOW LEGACY launcher (Windows x64; MSYS2 MINGW64 toolchain).
cmake_minimum_required(VERSION 3.20)
project(ShadowLegacyLauncher LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

set(IMGUI_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/imgui")
if(NOT EXISTS "${IMGUI_DIR}/imgui.cpp")
  message(FATAL_ERROR "Dear ImGui missing: git submodule update --init third_party/imgui")
endif()

find_package(PkgConfig REQUIRED)
pkg_check_modules(SDL2 REQUIRED IMPORTED_TARGET sdl2)
find_package(OpenGL REQUIRED)

add_executable(ShadowLegacy WIN32
  src/main.cpp src/app.cpp src/theme.cpp src/runner.cpp src/json.cpp src/art.cpp src/audio.cpp
  ${IMGUI_DIR}/imgui.cpp ${IMGUI_DIR}/imgui_draw.cpp ${IMGUI_DIR}/imgui_tables.cpp
  ${IMGUI_DIR}/imgui_widgets.cpp
  ${IMGUI_DIR}/backends/imgui_impl_sdl2.cpp ${IMGUI_DIR}/backends/imgui_impl_opengl3.cpp)
set(STB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/stb")
if(NOT EXISTS "${STB_DIR}/stb_image.h")
  message(FATAL_ERROR "stb missing: git submodule update --init third_party/stb")
endif()
target_include_directories(ShadowLegacy PRIVATE src ${IMGUI_DIR} ${IMGUI_DIR}/backends ${STB_DIR})
target_compile_definitions(ShadowLegacy PRIVATE UNICODE _UNICODE WINVER=0x0A00 _WIN32_WINNT=0x0A00)
target_link_libraries(ShadowLegacy PRIVATE PkgConfig::SDL2 OpenGL::GL comdlg32 shell32 mfplat mfreadwrite mfuuid ole32)
if(MINGW)
  # Self-contained exe: no libstdc++/libgcc DLL dependency (KI-008).
  target_link_options(ShadowLegacy PRIVATE -static-libgcc -static-libstdc++)
endif()
