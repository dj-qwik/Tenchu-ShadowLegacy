# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
#
# Shadow Legacy: configure-time patched copy of the pinned framework's gpu_gl_renderer.c
# (docs/phase5/SMOOTH_MOTION.md). Included from inject.cmake inside the deferred patch function.
#
# Defect (pinned PSXRecomp 578bd3b): Smooth motion learns display buffers from presents and
# keeps up to four, evicting only when a fifth appears. Tenchu's menus present a 640x478
# interlaced buffer at (0,2) that contains both 320x240 gameplay buffers, so after the menus
# every gameplay draw is attributed to that stale entry, no frame list ever matches its flip
# and nothing is generated (frame_gen noplan_why "newer list is another buffer").
# Fix: when a new buffer is learned, drop remembered buffers that overlap it first.
#
# The submodule is never modified: the patched copy lives in the build tree and replaces the
# upstream source in psx-runtime only. If the anchor text is missing (a framework bump changed
# it), configuration fails so the patch is re-checked rather than silently dropped.

function(shadow_legacy_patch_fg_buffers)
  get_target_property(_srcs psx-runtime SOURCES)
  set(_orig "")
  foreach(_s IN LISTS _srcs)
    if(_s MATCHES "runtime/src/gpu_gl_renderer\\.c$")
      set(_orig "${_s}")
    endif()
  endforeach()
  if(NOT _orig)
    message(STATUS "shadow-legacy: gpu_gl_renderer.c not in psx-runtime; Smooth motion buffer patch skipped")
    return()
  endif()
  file(READ "${_orig}" _text)
  set(_anchor "        if (k == s_fg_nbuf) {
            if (s_fg_nbuf == 4) {")
  string(FIND "${_text}" "${_anchor}" _at)
  if(_at LESS 0)
    message(FATAL_ERROR "shadow-legacy: Smooth motion buffer patch anchor not found in ${_orig} "
                        "(framework changed?). Re-check patches/common/fg_buffer_patch.cmake.")
  endif()
  set(_fix "        if (k == s_fg_nbuf) {
            /* Shadow Legacy patch (patches/common/fg_buffer_patch.cmake): forget buffers this
             * one overlaps, e.g. a 640x478 menu buffer covering both 320x240 game buffers;
             * left in place it claims every later draw and no list ever matches a flip. */
            for (int j = 0; j < s_fg_nbuf;) {
                const int *ob = s_fg_buf[j];
                if (ob[0] < disp[0] + disp[2] && disp[0] < ob[0] + ob[2] &&
                    ob[1] < disp[1] + disp[3] && disp[1] < ob[1] + ob[3]) {
                    memmove(s_fg_buf[j], s_fg_buf[j + 1], sizeof s_fg_buf[0] * (size_t)(s_fg_nbuf - j - 1));
                    s_fg_nbuf--;
                    s_fg_cur_buf = -1;
                } else {
                    j++;
                }
            }
            if (s_fg_nbuf == 4) {")
  string(REPLACE "${_anchor}" "${_fix}" _text "${_text}")
  set(_out "${CMAKE_BINARY_DIR}/shadow_legacy/gpu_gl_renderer.c")
  set(_old "")
  if(EXISTS "${_out}")
    file(READ "${_out}" _old)
  endif()
  if(NOT _old STREQUAL _text)
    file(WRITE "${_out}" "${_text}")
  endif()
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_orig}")
  list(TRANSFORM _srcs REPLACE "^.*runtime/src/gpu_gl_renderer\\.c$" "${_out}")
  set_target_properties(psx-runtime PROPERTIES SOURCES "${_srcs}")
  get_filename_component(_srcdir "${_orig}" DIRECTORY)
  # Quote includes resolve from the including file's directory first; point them back.
  set_source_files_properties("${_out}" TARGET_DIRECTORY psx-runtime
    PROPERTIES INCLUDE_DIRECTORIES "${_srcdir}")
  message(STATUS "shadow-legacy: + patched gpu_gl_renderer.c (Smooth motion stale-buffer fix)")
endfunction()
