# SPDX-License-Identifier: MIT
# Shadow Legacy patch layer for upstream title builds, injected without editing upstream:
#   cmake -S games/<id> ... -DCMAKE_PROJECT_INCLUDE=<repo>/patches/common/inject.cmake
# CMAKE_PROJECT_INCLUDE runs right after the title's project() call, before its targets
# exist, so the target edits are deferred to the end of the top-level directory.
# CMAKE_PROJECT_INCLUDE fires for every project() call (dependencies too): queue once.
get_property(_sl_queued GLOBAL PROPERTY SHADOW_LEGACY_PATCHES_QUEUED)
if(_sl_queued)
  return()
endif()
set_property(GLOBAL PROPERTY SHADOW_LEGACY_PATCHES_QUEUED TRUE)
set(SHADOW_LEGACY_PATCH_DIR "${CMAKE_CURRENT_LIST_DIR}")

function(shadow_legacy_apply_patches)
  if(NOT TARGET psx-runtime)
    message(WARNING "shadow-legacy: psx-runtime target not found; patches not applied")
    return()
  endif()
  if(WIN32)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/gpu_preference.c")
    message(STATUS "shadow-legacy: + gpu_preference.c (prefer discrete GPU on hybrid laptops)")
  endif()
endfunction()

cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL shadow_legacy_apply_patches)
