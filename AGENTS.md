# Working on SURGE-090

Read the [hardware handoff](docs/GEN3_HANDOFF.md) and [joint map](generations/gen3-experimental-3d/joint_map.json) before touching calibration, firmware, the dashboard or simulation. Preserve existing local edits and use the live joint map for saved settings.

The maintained dashboard is under `generations/gen3-experimental-3d/backend/`. Put pages, reusable components and data access in their existing folders. Keep the dashboard’s visual design and shared tokens.

Use the [repository guide](docs/REPOSITORY_LAYOUT.md) to run the offline checks. Keep credentials, device hints, run logs and build output local.
