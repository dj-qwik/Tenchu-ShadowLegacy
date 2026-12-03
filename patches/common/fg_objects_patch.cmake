# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Monkey Business Software
#
# Shadow Legacy: configure-time patched copy of the pinned framework's frame_gen.c (Smooth
# motion's camera fit). Included from inject.cmake.
#
# Replacement characters on the original drawing path (patches/common/model_replace.c) draw their
# own triangles, so Smooth motion had no identity for their vertices: stray identities of the
# dropped original triangles tore them into slivers in the in-between frames (user report
# 2026-12-03: "parts popping in and out"). They now report their own identities, marked in the
# top byte (0xA5). The camera fit must not count them: a smoothed character has thousands of
# moving vertices, enough to outvote the world and make the fit reject every in-between frame.
# This patch keeps marked vertices out of the fit (sampling, inlier counts, the minimums) and
# leaves them unpaired-as-camera, so they are placed as moving objects (camera-space lerp), as
# the game's own moving characters are.
#
# The submodule is never modified; if an anchor is missing (a framework bump), configuration fails.

macro(_sl_fo_replace)
  string(FIND "${_text}" "${_anchor}" _at)
  if(_at LESS 0)
    message(FATAL_ERROR "shadow-legacy: frame_gen.c patch anchor not found in ${_orig} "
                        "(framework changed?). Re-check patches/common/fg_objects_patch.cmake: ${_anchor}")
  endif()
  string(REPLACE "${_anchor}" "${_fix}" _text "${_text}")
endmacro()

function(shadow_legacy_patch_fg_objects)
  get_target_property(_srcs psx-runtime SOURCES)
  set(_orig "")
  foreach(_s IN LISTS _srcs)
    if(_s MATCHES "runtime/src/frame_gen\\.c$")
      set(_orig "${_s}")
    endif()
  endforeach()
  if(NOT _orig)
    message(STATUS "shadow-legacy: frame_gen.c not in psx-runtime; replacement-vertex fit patch skipped")
    return()
  endif()
  file(READ "${_orig}" _text)
  # 1. Mark the pairs whose vertices belong to replacement characters; count the others.
  set(_anchor "    v->pairs = np;
    uint8_t *in = (uint8_t *)calloc((size_t)np + 1, 1);")
  set(_fix "    v->pairs = np;
    /* Shadow Legacy (patches/common/fg_objects_patch.cmake): replacement-character vertices
     * (identity top byte 0xA5) are objects, never camera evidence. */
    uint8_t *sl_obj = (uint8_t *)calloc((size_t)np + 1, 1);
    uint32_t *sl_cam = (uint32_t *)malloc(((size_t)np + 1) * sizeof *sl_cam);
    uint32_t sl_ncam = 0;
    for (uint32_t i = 0; sl_obj && sl_cam && bi && i < np; i++) {
        sl_obj[i] = (uint8_t)((sb[bi[i]].id >> 24) == 0xA5u);
        if (!sl_obj[i]) sl_cam[sl_ncam++] = i;
    }
    uint8_t *in = (uint8_t *)calloc((size_t)np + 1, 1);")
  _sl_fo_replace()
  set(_anchor "    if (!a || !b || !bi || !hb || !in || !idx) { v->why = \"out of memory\"; goto done; }
    if (np < p->min_pairs) { v->why = \"few pairs\"; goto done; }")
  set(_fix "    if (!a || !b || !bi || !hb || !in || !idx || !sl_obj || !sl_cam) { v->why = \"out of memory\"; goto done; }
    if (sl_ncam < (uint32_t)p->min_pairs) { v->why = \"few pairs\"; goto done; }")
  _sl_fo_replace()
  # 2. RANSAC samples camera evidence only, and counts only it.
  set(_anchor "            for (int k = 0; k < 3; k++) { seed = seed * 1664525u + 1013904223u; s3[k] = (seed >> 8) % np; }")
  set(_fix "            for (int k = 0; k < 3; k++) { seed = seed * 1664525u + 1013904223u; s3[k] = sl_cam[(seed >> 8) % sl_ncam]; }")
  _sl_fo_replace()
  set(_anchor "            for (uint32_t i = 0; i < np; i++) c += (uint32_t)is_inlier(m, r.t, a[i], b[i], hb[i], p);")
  set(_fix "            for (uint32_t i = 0; i < np; i++) c += (uint32_t)(!sl_obj[i] && is_inlier(m, r.t, a[i], b[i], hb[i], p));")
  _sl_fo_replace()
  set(_anchor "                if ((in[i] = (uint8_t)is_inlier(m, best_r.t, a[i], b[i], hb[i], p))) idx[c++] = i;")
  set(_fix "                if ((in[i] = (uint8_t)(!sl_obj[i] && is_inlier(m, best_r.t, a[i], b[i], hb[i], p)))) idx[c++] = i;")
  _sl_fo_replace()
  set(_anchor "        for (uint32_t i = 0; i < np; i++) c += (in[i] = (uint8_t)is_inlier(m, best_r.t, a[i], b[i], hb[i], p));")
  set(_fix "        for (uint32_t i = 0; i < np; i++) c += (in[i] = (uint8_t)(!sl_obj[i] && is_inlier(m, best_r.t, a[i], b[i], hb[i], p)));")
  _sl_fo_replace()
  set(_anchor "        if ((float)c < p->min_inliers * (float)np || c < p->min_pairs) v->why = \"few inliers\";")
  set(_fix "        if ((float)c < p->min_inliers * (float)sl_ncam || c < p->min_pairs) v->why = \"few inliers\";")
  _sl_fo_replace()
  set(_anchor "done:
    v->ok = ok;
    free(idx);")
  set(_fix "done:
    v->ok = ok;
    free(idx);
    free(sl_obj); free(sl_cam);")
  _sl_fo_replace()
  set(_out "${CMAKE_BINARY_DIR}/shadow_legacy/frame_gen.c")
  set(_old "")
  if(EXISTS "${_out}")
    file(READ "${_out}" _old)
  endif()
  if(NOT _old STREQUAL _text)
    file(WRITE "${_out}" "${_text}")
  endif()
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_orig}")
  list(TRANSFORM _srcs REPLACE "^.*runtime/src/frame_gen\\.c$" "${_out}")
  set_target_properties(psx-runtime PROPERTIES SOURCES "${_srcs}")
  get_filename_component(_srcdir "${_orig}" DIRECTORY)
  set_source_files_properties("${_out}" TARGET_DIRECTORY psx-runtime
    PROPERTIES INCLUDE_DIRECTORIES "${_srcdir}")
  message(STATUS "shadow-legacy: + patched frame_gen.c (replacement vertices kept out of the camera fit)")
endfunction()
