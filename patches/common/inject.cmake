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
  # Clean quit (clean_exit.c, KI-032): stop the render thread before exit() runs the atexit
  # handlers and static destructors (it drew the menu overlay with a destroyed mutex).
  if(WIN32 AND NOT SHADOW_LEGACY_NO_CLEAN_EXIT)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/clean_exit.c")
    target_link_options(psx-runtime PRIVATE "-Wl,--wrap=exit")
    message(STATUS "shadow-legacy: + clean_exit.c (--wrap=exit: render thread stopped before exit)")
  endif()
  # Display-mode hook only on a real change (display_mode_dedupe.c): Tenchu rewrites GP1(08h)
  # every frame, which made each frame a render-thread sync and starved Smooth motion.
  if(NOT SHADOW_LEGACY_NO_DISPLAY_MODE_DEDUPE)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/display_mode_dedupe.c")
    target_link_options(psx-runtime PRIVATE "-Wl,--wrap=gr_display_mode_changed")
    message(STATUS "shadow-legacy: + display_mode_dedupe.c (--wrap=gr_display_mode_changed)")
  endif()
  # Vibration strength (SHADOW_RUMBLE, launcher Controls) and an env-gated virtual test pad:
  # pad_host.c wraps two SDL3 calls; host output only (docs/phase5/DEADZONE_RUMBLE.md).
  if(NOT SHADOW_LEGACY_NO_PAD_HOST)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/pad_host.c")
    # SDL3 names (the runtime's default backend maps the SDL2 calls onto these).
    # Also master volume (SHADOW_VOLUME) and stick sensitivity (SHADOW_STICK_SENS, SDL_GetGamepadAxis).
    target_link_options(psx-runtime PRIVATE "-Wl,--wrap=SDL_RumbleGamepad" "-Wl,--wrap=SDL_Init"
                        "-Wl,--wrap=SDL_GetGamepadAxis")
    message(STATUS "shadow-legacy: + pad_host.c (--wrap=SDL_RumbleGamepad, SDL_Init, SDL_GetGamepadAxis)")
  endif()
  # FSR 1 upscaling source grid (fsr_grid.c; Remastered R3, inert unless SHADOW_FSR=1).
  if(NOT SHADOW_LEGACY_NO_FSR_GRID)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/fsr_grid.c")
    target_link_options(psx-runtime PRIVATE "-Wl,--wrap=gl_renderer_present_vram"
                        "-Wl,--wrap=gl_renderer_present_wide_fbo" "-Wl,--wrap=gl_renderer_present")
    message(STATUS "shadow-legacy: + fsr_grid.c (--wrap=gl_renderer_present_vram, _wide_fbo, gl_renderer_present)")
  endif()
  # Smooth motion stale display-buffer fix (patched copy of one framework source, build tree only).
  if(NOT SHADOW_LEGACY_NO_FG_PATCH)
    include("${SHADOW_LEGACY_PATCH_DIR}/fg_buffer_patch.cmake")
    shadow_legacy_patch_fg_buffers()
    # Replacement characters' vertices stay out of Smooth motion's camera fit (objects only).
    include("${SHADOW_LEGACY_PATCH_DIR}/fg_objects_patch.cmake")
    shadow_legacy_patch_fg_objects()
  endif()
  # Widescreen HUD corner anchoring (docs/phase5/HUD_WIDESCREEN.md): a guarded wrap of the
  # title's sprite routine that tags HUD packets; inert at 4:3. Title from the source folder.
  get_filename_component(_sl_game "${CMAKE_SOURCE_DIR}" NAME)
  if(_sl_game MATCHES "^tenchu[12]$" AND NOT SHADOW_LEGACY_NO_HUD_ANCHOR)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/hud_anchor.c")
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/hud_anchor.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
    message(STATUS "shadow-legacy: + hud_anchor.c (${_sl_game} widescreen HUD corners)")
    if(_sl_game STREQUAL "tenchu2")   # Mission Editor widescreen gate (activation + VBlank clock)
      # Intro / menu speed (menu_budget.c, same package): PGXP suspended + 4:3 while MENU.EXE runs.
      target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/menu_budget.c")
      set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/menu_budget.c" TARGET_DIRECTORY psx-runtime
        PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
      add_custom_command(TARGET psx-runtime POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_directory
                "${SHADOW_LEGACY_PATCH_DIR}/mods/shadow.widescreen"
                "$<TARGET_FILE_DIR:psx-runtime>/mods/bundled/shadow.widescreen"
        COMMENT "shadow-legacy: staging mods/bundled/shadow.widescreen"
        VERBATIM)
    endif()
  endif()
  # Optional extended draw distance (draw_distance.c; inert unless SHADOW_DRAW_DISTANCE=1).
  if(_sl_game MATCHES "^tenchu[12]$" AND NOT SHADOW_LEGACY_NO_DRAW_DISTANCE)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/draw_distance.c")
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/draw_distance.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
    message(STATUS "shadow-legacy: + draw_distance.c (${_sl_game}, opt-in at launch)")
    # Its package (activation needs a resolved plan). POST_BUILD steps run in the order they
    # were added; this deferred one follows the framework's wipe-and-stage of mods/bundled.
    add_custom_command(TARGET psx-runtime POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_directory
              "${SHADOW_LEGACY_PATCH_DIR}/mods/shadow.draw-distance"
              "$<TARGET_FILE_DIR:psx-runtime>/mods/bundled/shadow.draw-distance"
      COMMENT "shadow-legacy: staging mods/bundled/shadow.draw-distance"
      VERBATIM)
  endif()
  # Right stick = look for analog pads (right_stick_look.c; Tenchu 2; inert unless
  # SHADOW_RIGHT_STICK_LOOK=1). Tenchu 1's digital pad is covered by the launcher's input.ini map.
  if(_sl_game MATCHES "^tenchu[12]$" AND NOT SHADOW_LEGACY_NO_RIGHT_STICK_LOOK)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/right_stick_look.c")
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/right_stick_look.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
    message(STATUS "shadow-legacy: + right_stick_look.c (${_sl_game}, opt-in at launch)")
    add_custom_command(TARGET psx-runtime POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_directory
              "${SHADOW_LEGACY_PATCH_DIR}/mods/shadow.controls"
              "$<TARGET_FILE_DIR:psx-runtime>/mods/bundled/shadow.controls"
      COMMENT "shadow-legacy: staging mods/bundled/shadow.controls"
      VERBATIM)
  endif()
  # Optional orbit camera on the right stick (modern_camera.c; inert unless SHADOW_MODERN_CAMERA=1).
  if(_sl_game MATCHES "^tenchu[12]$" AND NOT SHADOW_LEGACY_NO_MODERN_CAMERA)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/modern_camera.c")
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/modern_camera.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
    message(STATUS "shadow-legacy: + modern_camera.c (${_sl_game}, opt-in at launch)")
  endif()
  # Remastered replacement models (model_replace.c; both games; inert unless SHADOW_MODEL_PACK):
  # guest-invisible swap at the renderer facade, see the file header.
  if(_sl_game MATCHES "^tenchu[12]$" AND NOT SHADOW_LEGACY_NO_MODEL_REPLACE)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/model_replace.c")
    # Host scene layer (R6d): needs the patched renderer (fg_buffer_patch.cmake) and
    # modern_camera.c (moon direction).
    set(_sl_mr_defs "SHADOW_LEGACY_GAME_${_sl_game}=1")
    if(NOT SHADOW_LEGACY_NO_HOST_SCENE AND NOT SHADOW_LEGACY_NO_FG_PATCH AND NOT SHADOW_LEGACY_NO_MODERN_CAMERA)
      list(APPEND _sl_mr_defs "SHADOW_LEGACY_HOST_SCENE=1")
    endif()
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/model_replace.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "${_sl_mr_defs}")
    target_link_options(psx-runtime PRIVATE "-Wl,--wrap=pgxp_get_precise_vertex"
      "-Wl,--wrap=gr_set_precise_triangle" "-Wl,--wrap=gr_set_semi_transparency"
      "-Wl,--wrap=gr_set_texture_window" "-Wl,--wrap=gr_draw_flat_triangle"
      "-Wl,--wrap=gr_set_depth_triangle" "-Wl,--wrap=gr_draw_textured_rect"
      "-Wl,--wrap=gr_draw_textured_rect_scaled"
      "-Wl,--wrap=gr_draw_gouraud_triangle" "-Wl,--wrap=gr_draw_textured_triangle"
      "-Wl,--wrap=gr_draw_shaded_textured_triangle")
    message(STATUS "shadow-legacy: + model_replace.c (${_sl_game}, opt-in replacement models)")
  endif()
  # R5a research hook for replacement models (model_spike.c; Tenchu 1; inert unless
  # SHADOW_MODEL_SPIKE is set by a developer). Its package lets activation allocate a GPU arena.
  if(_sl_game STREQUAL "tenchu1" AND NOT SHADOW_LEGACY_NO_MODEL_SPIKE)
    target_sources(psx-runtime PRIVATE "${SHADOW_LEGACY_PATCH_DIR}/model_spike.c")
    set_source_files_properties("${SHADOW_LEGACY_PATCH_DIR}/model_spike.c" TARGET_DIRECTORY psx-runtime
      PROPERTIES COMPILE_DEFINITIONS "SHADOW_LEGACY_GAME_${_sl_game}=1")
    add_custom_command(TARGET psx-runtime POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_directory
              "${SHADOW_LEGACY_PATCH_DIR}/mods/shadow.model-spike"
              "$<TARGET_FILE_DIR:psx-runtime>/mods/bundled/shadow.model-spike"
      COMMENT "shadow-legacy: staging mods/bundled/shadow.model-spike"
      VERBATIM)
    message(STATUS "shadow-legacy: + model_spike.c (tenchu1, research hook, env-gated)")
  endif()
  # Static (AOT) overlay shard built from the player's disc by scripts/aot_static.sh with
  # our profile patches/<id>/aot/overlays.json: the title's secondary executables
  # (MAIN/MENU/... EXE) as native code. Upstream title CMakeLists pass no
  # GAME_OVERLAY_STATIC_C, so we add the same sources and define the runtime does.
  set(_sl_static "${CMAKE_SOURCE_DIR}/generated/overlays_static.c")
  if(EXISTS "${_sl_static}" AND NOT SHADOW_LEGACY_NO_AOT)
    get_target_property(_sl_defs psx-runtime COMPILE_DEFINITIONS)
    if(_sl_defs MATCHES "PSX_HAS_OVERLAY_DISPATCH")
      message(STATUS "shadow-legacy: title already links a static overlay shard; not adding ours")
    else()
      file(GLOB _sl_parts CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/generated/overlays_static_[0-9][0-9][0-9][0-9].c")
      list(SORT _sl_parts)
      list(LENGTH _sl_parts _sl_n)
      target_sources(psx-runtime PRIVATE "${_sl_static}" ${_sl_parts})
      target_compile_definitions(psx-runtime PRIVATE PSX_HAS_OVERLAY_DISPATCH=1)
      message(STATUS "shadow-legacy: + AOT static overlay shard (${_sl_n} units) from generated/overlays_static.c")
    endif()
  else()
    message(STATUS "shadow-legacy: no AOT static overlay shard (run scripts/aot_static.sh)")
  endif()
  # PGXP hook flavour (docs/phase5/PGXP_TENCHU.md): the same defines the framework's
  # psxrecomp_add_game_runtime(... PGXP) option sets, applied here because the upstream
  # title CMakeLists do not pass it. The generated C and the AOT shard already carry the
  # PGXP_*() hook sites, so nothing is regenerated; only the compile define changes.
  # PGXP itself stays off until [video] geometry_correction (or the PGXP mod) arms it.
  # The framework's published flavour file (psxrecomp_overlay_flavor-*.txt) still reads 0;
  # only release packaging reads it, and we do not use that path.
  if(SHADOW_LEGACY_PGXP)
    target_compile_definitions(psx-runtime PRIVATE PSX_PGXP=1 PSX_OVERLAY_FLAVOR=2)
    message(STATUS "shadow-legacy: + PGXP hook flavour (PSX_PGXP=1, overlay flavour 2)")
  endif()
endfunction()

cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL shadow_legacy_apply_patches)
