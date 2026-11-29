/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 Monkey Business Software
 *
 * Ask hybrid-graphics drivers to run this executable on the discrete GPU.
 * NVIDIA Optimus and AMD PowerXpress/Switchable Graphics look for these exported
 * symbols in the *executable* at process start. Without them, laptops default
 * OpenGL to the integrated GPU (observed: Intel UHD 770 instead of RTX 4050, which
 * left Tenchu GPU-bound at ~38 fps on the title screen and starved the audio
 * output). See KNOWN_ISSUES.md KI-007 / KI-012.
 */
#if defined(_WIN32)
#include <stdint.h>
__declspec(dllexport) uint32_t NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
#endif
