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
# Fix 1: when a new buffer is learned, drop remembered buffers that overlap it first.
#
# Defect 2 (KI-024): the redraw method starts each in-between frame from the displayed
# buffer's live surface and copies a view's edge strips from it. Tenchu starts drawing its
# next frame into that buffer one VBlank after the flip, while those in-between frames are
# still being shown (about a third of them), so they showed a half-drawn future frame: black
# where near walls belong, things at their next position (trails).
# Fix 2: a copy of the displayed buffer taken at the flip (fg_seed.inc.c) is read instead.
# SHADOW_FG_SEED=0 restores the framework's behaviour for A/B diagnosis.
#
# Diagnostics in frame_gen JSON: sl_late [draws into the displayed buffer after its flip,
# flips with such draws, of those while generation was pending], sl_cnt [displayed buffer
# before / after its second VBlank, other buffer before / after], sl_buf [buffers learned],
# sl_seed [in-between frames seeded from the copy, from the live surface, drawn after the game
# had started drawing into their source buffer].
#
# The submodule is never modified: the patched copy lives in the build tree and replaces the
# upstream source in psx-runtime only. If the anchor text is missing (a framework bump changed
# it), configuration fails so the patch is re-checked rather than silently dropped.

# Replace the one occurrence of _anchor with _fix in _text (caller's scope); fail if absent.
macro(_sl_fg_replace)
  string(FIND "${_text}" "${_anchor}" _at)
  if(_at LESS 0)
    message(FATAL_ERROR "shadow-legacy: Smooth motion patch anchor not found in ${_orig} "
                        "(framework changed?). Re-check patches/common/fg_buffer_patch.cmake: ${_anchor}")
  endif()
  string(REPLACE "${_anchor}" "${_fix}" _text "${_text}")
endmacro()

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
  # 1. Stale-buffer fix.
  set(_anchor "        if (k == s_fg_nbuf) {
            if (s_fg_nbuf == 4) {")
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
  _sl_fg_replace()
  # 2. Diagnostics (KI-024): draws that reach the displayed buffer after its flip.
  set(_anchor "    if (tb >= 0 && tb != s_fg_cur_buf) {
        if (s_fg_cur_buf >= 0) {
            fg_rotate();")
  set(_fix "    if (tb >= 0 && s_fg_have_last && s_fg_buf[tb][0] == s_fg_last_dx &&
        s_fg_buf[tb][1] == s_fg_last_dy) {   /* Shadow Legacy: KI-024 counters */
        s_sl_late_draws++;
        if (s_sl_late_flip != s_fg_flips) { s_sl_late_flip = s_fg_flips; s_sl_late_frames++; }
        if (s_fg_pending) s_sl_late_pending++;
    }
    if (tb >= 0) s_sl_cnt[(s_fg_have_last && s_fg_buf[tb][0] == s_fg_last_dx &&
                           s_fg_buf[tb][1] == s_fg_last_dy) ? 0 : 1][s_sl_dup]++;
${_anchor}")
  _sl_fg_replace()
  set(_anchor "static void fg_list_close(FgList *l, const int disp[4]);")
  set(_fix "${_anchor}
static uint64_t s_sl_late_draws = 0, s_sl_late_frames = 0, s_sl_late_pending = 0, s_sl_late_flip = 0;
static uint64_t s_sl_cnt[2][2];
static int s_sl_dup;")
  _sl_fg_replace()
  set(_anchor "\\\"end_phase\\\":%llu\",")
  set(_fix "\\\"end_phase\\\":%llu,\\\"sl_late\\\":[%llu,%llu,%llu],\\\"sl_cnt\\\":[%llu,%llu,%llu,%llu],\\\"sl_buf\\\":[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d],\\\"sl_seed\\\":[%llu,%llu,%llu]\",")
  _sl_fg_replace()
  set(_anchor "        (unsigned long long)s_fg_end_phase);")
  set(_fix "        (unsigned long long)s_fg_end_phase,
        (unsigned long long)s_sl_late_draws, (unsigned long long)s_sl_late_frames,
        (unsigned long long)s_sl_late_pending,
        (unsigned long long)s_sl_cnt[0][0], (unsigned long long)s_sl_cnt[0][1],
        (unsigned long long)s_sl_cnt[1][0], (unsigned long long)s_sl_cnt[1][1],
        s_fg_nbuf, s_fg_buf[0][0], s_fg_buf[0][1], s_fg_buf[0][2], s_fg_buf[0][3],
        s_fg_buf[1][0], s_fg_buf[1][1], s_fg_buf[1][2], s_fg_buf[1][3], s_fg_last_dx, s_fg_last_dy,
        (unsigned long long)s_sl_seed_used, (unsigned long long)s_sl_seed_fallback,
        (unsigned long long)s_sl_seed_exposed);")
  _sl_fg_replace()
  set(_anchor "    s_fg_flips++;
")
  set(_fix "    s_fg_flips++;
    s_sl_dup = 0;
")
  _sl_fg_replace()
  set(_anchor "        s_fg_dups++;
")
  set(_fix "        s_fg_dups++;
        s_sl_dup = 1;
")
  _sl_fg_replace()
  # 3. KI-024 fix: in-between frames start from (and take edge strips from) a copy of the
  #    displayed buffer made at the flip (fg_seed.inc.c), not its live surface, which Tenchu
  #    is already redrawing with its next frame while they are shown.
  file(READ "${SHADOW_LEGACY_PATCH_DIR}/fg_seed.inc.c" _seed)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${SHADOW_LEGACY_PATCH_DIR}/fg_seed.inc.c")
  set(_anchor "static int fg_generate(double t, int swap) {")
  set(_fix "${_seed}${_anchor}")
  _sl_fg_replace()
  set(_anchor "        fg_blit2(s_hr_fbo, s_fg_hr_fbo, b->disp[0] * S, dy * S, L->disp[0] * S, ly * S, b->disp[2] * S, dh * S);
        if (iw >= 0) fg_blit2(s_wide_fbo[iw], s_fg_w_fbo, 0, dy * S, 0, ly * S, g_wide_w * S, dh * S);
    }
    GLuint t0")
  set(_fix "        if (sl_seed_valid(s_fg_pb)) s_sl_seed_used++; else s_sl_seed_fallback++;   /* Shadow Legacy: KI-024 */
        if (s_sl_late_flip == s_fg_flips) s_sl_seed_exposed++;   /* the game already drew into it */
        sl_seed_blit(s_fg_pb, s_hr_fbo, s_fg_hr_fbo, b->disp[0] * S, dy * S, L->disp[0] * S, ly * S, b->disp[2] * S, dh * S);
        if (iw >= 0) sl_seed_blit(s_fg_pb, s_wide_fbo[iw], s_fg_w_fbo, 0, dy * S, 0, ly * S, g_wide_w * S, dh * S);
    }
    GLuint t0")
  _sl_fg_replace()
  set(_anchor "            if (ml) fg_blit2(src, dst, (bx0 + x1) * S, (y1 + sdy) * S, (bx0 + x1) * S, y1 * S, ml * S, h * S);
            if (mr) fg_blit2(src, dst, (bx0 + x2 - mr) * S, (y1 + sdy) * S, (bx0 + x2 - mr) * S, y1 * S, mr * S, h * S);
            if (mt) fg_blit2(src, dst, (bx0 + x1) * S, (y1 + sdy) * S, (bx0 + x1) * S, y1 * S, w * S, mt * S);
            if (mb) fg_blit2(src, dst, (bx0 + x1) * S, (y2 - mb + sdy) * S, (bx0 + x1) * S, (y2 - mb) * S, w * S, mb * S);")
  set(_fix "            /* Shadow Legacy: KI-024, the newer frame as it was at the flip */
            if (ml) sl_seed_blit(s_fg_pb, src, dst, (bx0 + x1) * S, (y1 + sdy) * S, (bx0 + x1) * S, y1 * S, ml * S, h * S);
            if (mr) sl_seed_blit(s_fg_pb, src, dst, (bx0 + x2 - mr) * S, (y1 + sdy) * S, (bx0 + x2 - mr) * S, y1 * S, mr * S, h * S);
            if (mt) sl_seed_blit(s_fg_pb, src, dst, (bx0 + x1) * S, (y1 + sdy) * S, (bx0 + x1) * S, y1 * S, w * S, mt * S);
            if (mb) sl_seed_blit(s_fg_pb, src, dst, (bx0 + x1) * S, (y2 - mb + sdy) * S, (bx0 + x1) * S, (y2 - mb) * S, w * S, mb * S);")
  _sl_fg_replace()
  set(_anchor "    if (s_fg_reproject && B) rp_snapshot_list((int)(B - s_fg_l), B->disp);")
  set(_fix "${_anchor}
    if (!s_fg_reproject && B) sl_seed_take((int)(B - s_fg_l), B->disp, B->wide);   /* Shadow Legacy: KI-024 */")
  _sl_fg_replace()
  set(_anchor "        if (s_ctx) { fg_surfaces_free(); rp_free(); }")
  set(_fix "        if (s_ctx) { fg_surfaces_free(); rp_free(); sl_seed_free(); }")
  _sl_fg_replace()
  # 4. Host scene layer (Remastered R6d, docs/phase6/R6D_HOST_SCENE.md): one render-thread
  #    command (RTH_SL_HOST) that draws a replacement character with our own program, in the
  #    game's order, into the targets the game's triangles use; kept by Smooth motion.
  if(NOT SHADOW_LEGACY_NO_HOST_SCENE)
    file(READ "${SHADOW_LEGACY_PATCH_DIR}/host_scene.h" _hs_h)
    file(READ "${SHADOW_LEGACY_PATCH_DIR}/host_scene.inc.c" _hs_c)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
                 "${SHADOW_LEGACY_PATCH_DIR}/host_scene.h" "${SHADOW_LEGACY_PATCH_DIR}/host_scene.inc.c")
    set(_anchor "RTH_FRAME, RTH_FG_SRC, RTH_DEPTH, RTH_HD_NOTE, RTH_DITHER, RTH_WIDE_FEEDBACK, RTH_FIELD")
    set(_fix "${_anchor}, RTH_SL_HOST /* Shadow Legacy host scene */")
    _sl_fg_replace()
    set(_anchor "static int fg_op_kept(uint16_t op) {
    switch (op) {
")
    set(_fix "/* ---- Shadow Legacy host scene layer (patches/common/host_scene.*) ---- */
${_hs_h}
${_hs_c}
static int fg_op_kept(uint16_t op) {
    switch (op) {
    case RTH_SL_HOST:
")
    _sl_fg_replace()
    set(_anchor "    case RTH_LINE: case RTH_SHADED_LINE:
        tb = fg_buf_of(s_area_x1, s_area_y1);")
    set(_fix "    case RTH_LINE: case RTH_SHADED_LINE: case RTH_SL_HOST:
        tb = fg_buf_of(s_area_x1, s_area_y1);")
    _sl_fg_replace()
    set(_anchor "        case RTH_SEMI:    glb_set_semi_transparency(v[0], v[1]); break;")
    set(_fix "        case RTH_SL_HOST: sl_hs_exec(pl, h.bytes); break;   /* Shadow Legacy host scene */
${_anchor}")
    _sl_fg_replace()
    set(_anchor "    case RTH_SEMI:      glb_set_semi_transparency(v[0], v[1]); break;")
    set(_fix "    case RTH_SL_HOST:   sl_hs_exec(payload, c->payload); break;   /* Shadow Legacy host scene */
${_anchor}")
    _sl_fg_replace()
    message(STATUS "shadow-legacy: + host scene layer in the patched renderer (RTH_SL_HOST)")
  endif()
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
