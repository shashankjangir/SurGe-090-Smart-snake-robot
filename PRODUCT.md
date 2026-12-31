# SURGE 090 — Smart Snake Robot Control Platform

## Product Overview
SURGE 090 is a modular snake robot control and simulation platform. Each robot generation has its own website and start command. They share no code:

- **Gen 2.1 (`legacy/gen2-st3215/backend/web_dashboard/`, port 5003):** Planar 11-link / 10-yaw-joint serpenoid locomotion console with mathematical path drawing, PyBullet simulation, gamepad control, and live telemetry.
- **Gen 3 (`generations/gen3-experimental-3d/backend/web_dashboard/`, port 5000):** Experimental 13-link / 12-joint (6 pitch + 6 yaw, ±110° hardware clamp) 3D spatial locomotion console with separate Simulation (PyBullet + 3D viewport + ML gaits) and Hardware (ST3215 bus diagnostics, calibration, per-joint pose capture, run journal, quick presets) workspaces.
- **Phone Controller (`/phone`):** Mobile touch-pad controller paired via local session.
- **3D Viewer (`/3d`, Gen 2.1 only):** Standalone Three.js viewport.

## Users & Modes
- **Operators:** Authenticate via operator session/lease to command motion, run PyBullet simulations, calibrate joints, capture taught poses, and save presets.
- **Viewers:** Read-only access to live telemetry, simulation status, and run history. Operator-only actions explain their lock on hover; Emergency Stop (`#floating-stop-btn`) is always accessible.
- **Surface Mode:** Primarily **Operate** (high-clarity robotics telemetry, exact tabular numbers, safety confirmations) paired with **Experience** signature moments (pixel-snake headline, distorted glass, announcement ticker, and sticker accents).
