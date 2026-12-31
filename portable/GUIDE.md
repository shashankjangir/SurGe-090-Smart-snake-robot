# Use the project on any PC

The whole project lives on the SSD: code, robot runs, trained policies, documents, and its own Python with all
training packages. Plug it into any 64-bit Windows PC and work in the same folder. Nothing is installed on the
PC and nothing needs copying back. The drive letter does not matter.

| Double-click in the project folder | What it does |
| --- | --- |
| `Start Dashboard.cmd` | Opens the dashboard at http://127.0.0.1:5000/gen3 |
| `Check This PC.cmd` | Tests the PC and finds how many robots it can train at once |
| `Train.cmd` | Starts a new training run of 5 million steps |

## On a new PC

1. Plug in the SSD and open the project folder.
2. Double-click `Check This PC.cmd`. The first GPU test can sit quietly for a few minutes. Do this each time you
   change PC, because training uses the numbers from the last check.
3. Read the last line:

| Last line | Meaning |
| --- | --- |
| GPU training is ready | Training uses the number of robots it found |
| Training will run on the processor | No usable NVIDIA GPU. Training works but is slower |
| Training cannot run | Read the FAIL lines above it |

A GPU needs NVIDIA driver 580 or newer. Type `nvidia-smi` in PowerShell to see the version.

## On a Raspberry Pi

This runs the dashboard only, not training. It needs a Raspberry Pi 4 or 5 with **64-bit** Raspberry Pi OS and its
desktop. Python 3.11 and 3.13 packages are already on the SSD, so no internet is needed.

1. Plug the SSD into a blue USB 3 port and wait for it to appear on the desktop.
2. Open a terminal and run:

```bash
cd /media/$USER/*/"1. SurGe 090 Smart snake robot"
bash start-pi.sh
```

The browser opens http://127.0.0.1:5000/gen3. Press Ctrl+C in the terminal to close the dashboard. Then leave the
folder and eject the SSD from the file manager before unplugging it:

```bash
cd ~
```

- Simulation uses MuJoCo. PyBullet has no ready-made Raspberry Pi version, so the old PyBullet simulator in Old Training Methods cannot start there.
- For the robot, choose the transmitter's port in **Hardware**, usually `/dev/ttyUSB0` or `/dev/ttyACM0`. If the Pi
  refuses permission, run `sudo usermod -aG dialout $USER`, then restart the Pi.
- Use the official power supply. An SSD on a weak supply can disconnect.

## Train

In the dashboard, open **ML Training**, enter the steps in millions and select **Start training**.
**Save and stop** ends early without losing progress. **Continue last run** adds more steps.
Closing the dashboard makes that training save itself first and then stop. Wait a few seconds before unplugging the SSD.

Choose how to watch. You can switch at any time and the run continues:

- **Live Training** shows one robot's real attempts, failures and restarts. All robots slow down to the speed you
  choose, so learning is slower.
- **Fast Training** trains at full speed without a picture. Use it for long runs.
- **Live Preview** trains near full speed while a separate robot shows the newest learned behaviour.

Each type of place keeps one layout until the robot reaches 80% of its last tries there. After that, every attempt
gets a new random layout, goal and difficulty.

For long runs, open PowerShell in the project folder and use:

```powershell
.\Train.cmd -Steps 100000000 -Name lab1
```

Press Ctrl+C once to stop and wait for `Saved policy`. It also saves every 2 minutes. To continue the newest run,
give the new total number of steps:

```powershell
.\Train.cmd -Resume -Steps 200000000
```

## Before unplugging

Stop training, close the dashboard window, then eject the SSD in Windows. exFAT drives can lose files if they are
pulled out while something is writing.

Keep a second copy of the project somewhere. The SSD is now the only place new results are saved.

## What stays on each PC

- Browser choices, such as controller sensitivity and the last training options, are kept by that PC's browser.
- The transmitter's COM port can differ. Select it again before using the robot.
- Building or uploading firmware needs PlatformIO on that PC.
- Git may report "dubious ownership" on a new PC. Run this once there, in the project folder:

```powershell
git config --global --add safe.directory ((Get-Location).Path -replace '\\','/')
```

## Problems

| Problem | What to do |
| --- | --- |
| Windows warns about the file | Choose **More info**, then **Run anyway** |
| Scripts are blocked by a policy | Ask the lab admin |
| Port 5000 is already used | Close the other dashboard, or run `& ".\Start Dashboard.cmd" -Port 5001` |
| Out of memory during training | Add `-Robots 512`, or 256 |
| "The robot values changed" | The robot model was edited. Start a new run |
| GPU training fails, but you want to continue | Add `-Device cpu` |
| The `portable\python` folder is lost or damaged | On the laptop, run `.\portable\setup.ps1` |

## What the results mean

- **Goals reached** is the share of benchmark places solved. Training never sees those layouts.
- **Best fixed gait** is the best of eight ordinary gaits, picked afterwards for each place. A useful policy beats it.
- The robot model still has estimated weights and floor grip, so policies run in simulation only. The
  dashboard refuses to send them to the real robot.
