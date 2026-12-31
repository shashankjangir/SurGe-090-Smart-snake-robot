# Open-sourcing the project on GitHub

This page preserves a dated research, planning, or verification record. It describes what the linked pages said on the day they were read. Use the [current handoff](../GEN3_HANDOFF.md) and [setup guide](../START_HERE.md) for the maintained application.

Date: 2026-12-28. Sources are the owners' own pages, except where marked. No form was filled in, and nothing was published. This is not legal advice.

## Short answer

- **Can it be open source? Yes, once the rights are settled.** The GitHub repository is already public, but it has no licence, so it is only visible, not open source. See [this repository today](#5-this-repository-today).
- **Will that get the OpenAI benefits? Probably not yet.** The programme is open, but it is for maintainers of projects people already use. A repository with almost no users does not match what OpenAI says it looks for. Applying is allowed, but do not count on it.
- **Publish because you want to share the robot**, not to get free ChatGPT Pro. Apply later, when there are users, outside contributors and releases to show.
- **Suggested licences (my judgement):** Apache-2.0 for code and firmware, CERN-OHL-P-2.0 for CAD and wiring, CC BY 4.0 for guides. To make others share their changes, use GPL-3.0 and CERN-OHL-S-2.0 instead.
- **Before the next push:** revoke or change any real password or key, check the whole Git history, and keep files under GitHub's 100 MiB limit.

## 1. OpenAI programmes

### Codex for Open Source: the main one, still open

| Question | What OpenAI says |
| --- | --- |
| Launch | A [6 March 2026 OpenAI post](https://openai.com/index/codex-security-now-in-research-preview/) says it had recently started taking in a first group of maintainers |
| Benefits | Six months of ChatGPT Pro with Codex, API credits for maintainer work, and conditional access to Codex Security ([form](https://openai.com/form/codex-for-oss/)) |
| Are all benefits guaranteed? | No. An approved person may get one or more, and length and scope can vary ([terms, section 1](https://learn.chatgpt.com/docs/codex-for-oss-terms)) |
| Who it is for | Maintainers of active projects with "meaningful usage, broad adoption, or clear importance to the software ecosystem" ([form](https://openai.com/form/codex-for-oss/)) |
| How they choose | Repository usage, ecosystem importance, active maintenance, your role, and programme capacity ([terms, section 2](https://learn.chatgpt.com/docs/codex-for-oss-terms)). The form counts pull request review, issue triage and releases as maintenance |
| Star or download minimum | None is published on the [form](https://openai.com/form/codex-for-oss/), [programme page](https://developers.openai.com/community/codex-for-oss) or [terms](https://learn.chatgpt.com/docs/codex-for-oss-terms) |
| How to apply | The [form](https://openai.com/form/codex-for-oss/) asks for name, ChatGPT account email, public profile URL, public repository URL, and primary or core maintainer role |
| Deadline | None shown. Applications are reviewed on a rolling basis, and selected people are emailed ([form](https://openai.com/form/codex-for-oss/)) |
| Countries | The terms name no countries. The offer is void where the law prohibits it ([terms, section 9](https://learn.chatgpt.com/docs/codex-for-oss-terms)). You need a ChatGPT account, so check the [supported countries list](https://help.openai.com/en/articles/7947663-chatgpt-and-openai-api-supported-countries-and-territories) |

**Would a brand-new repository qualify?** Nothing in the wording bans it. The form also invites projects that do not fit neatly, if they play an important role in the ecosystem and the applicant explains why ([form](https://openai.com/form/codex-for-oss/)). But a new hobby robot has no usage, adoption or maintenance record to show, so my reading is that approval is unlikely.

Terms that matter ([full terms](https://learn.chatgpt.com/docs/codex-for-oss-terms)):

- OpenAI can refuse, change, pause or cancel at any time, and its decisions are final.
- Benefits are personal. They cannot be sold, shared or transferred.
- False or incomplete information, or using several accounts, can lead to rejection or removal.
- Do not put confidential information in the application. OpenAI does not promise to keep it confidential.
- You are responsible for any tax.

**Possibly the "launch" you heard about:** search results show posts by Charlie Marsh on X saying the programme was [renewed in September 2026 and doubled from 5,000 to 10,000 grants](https://x.com/charliermarsh/status/2099965140233847246), with a [December reminder](https://x.com/charliermarsh/status/2132966720578953538). X blocked direct reading, and the OpenAI pages above do not give this number. Treat it as **not verified**.

### Codex Open Source Fund: older, form still online

- Announced on [16 April 2025](https://openai.com/index/introducing-o3-and-o4-mini/) as a $1 million initiative.
- The [form](https://openai.com/form/codex-open-source-fund/) offers grants of up to $25,000 in API credits. These are credits, not cash.
- It says applications are reviewed on an ongoing basis. It lists no eligibility rules and no deadline.
- It asks what the project is and how you would use the credits. The GitHub link is optional.
- **Status is unclear.** The form still loads, but the newer [programme page](https://developers.openai.com/community/codex-for-oss) says the fund now supports maintainers through Codex for Open Source. I could not confirm that separate grants are still made.
- With no usage rule stated, this wording excludes a small project less clearly. A real plan for using the API would still be needed.

### Other OpenAI programmes

- **Patch the Planet** (22 June 2026) is security help for critical software. Its first projects include cURL, Python and Go ([announcement](https://openai.com/index/patch-the-planet/)). It is not a fit for this project.
- **Codex for Students** gives $100 of ChatGPT credits for Codex. It needs no open-source project, but is only for verified students enrolled at degree-granting universities in, and living in, the US or Canada ([programme page](https://developers.openai.com/community/students)).

I found no separate OpenAI open-source programme launched in late 2026. OpenAI's [community page](https://developers.openai.com/community) lists only Codex for Open Source under that heading.

## 2. Similar programmes from other companies

| Programme | Offer | Fit for a new small project |
| --- | --- | --- |
| [Claude for Open Source](https://claude.com/contact-sales/claude-for-oss) (Anthropic) | Six months of Claude Ultra. Open, with no fixed closing date and a cap of 10,000 people ([terms](https://www.anthropic.com/claude-for-oss-terms)) | Unlikely now; see below |
| [Copilot Pro for maintainers](https://docs.github.com/en/copilot/how-tos/copilot-on-github/set-up-copilot/enable-copilot/set-up-for-teachers-and-os-maintainers) (GitHub) | Free Copilot Pro, rechecked monthly | Unlikely. It is for popular repositories, and the page gives no number |
| [Secure Open Source Fund](https://github.com/open-source/github-secure-open-source-fund) (GitHub) | $10,000 per project plus security training. Rolling applications | Any current maintainer aged 18 or over in a supported region may apply, but selection is based on security impact, so unlikely |
| [GitHub Sponsors](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors) | Lets people donate to you. No GitHub fee on personal-account sponsorships | **Usable.** Open to anyone who contributes to open source and lives in a supported region. It brings no money by itself |

Claude for Open Source needs one of these ([terms, section 2](https://www.anthropic.com/claude-for-oss-terms)):

- 500 dependent repositories or 100 dependent packages
- 200,000 monthly downloads
- a maintainer role in a recognised project
- 100 merged pull requests in other people's repositories in 12 months
- 20 outside contributors with merged pull requests in 12 months
- an OpenSSF criticality score of 0.4

There is also a discretionary route for projects the ecosystem depends on. Every applicant must be 18 or over, have a GitHub account at least two years old, have public activity in the last 90 days, and work on a project with an OSI-approved licence.

## 3. What GitHub says about publishing

### Public with no licence

- Normal copyright applies. You keep all rights, and others may not copy, distribute or build on the work ([GitHub: licensing a repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)).
- Other GitHub users can still view and fork a public repository ([Terms of Service, D.5](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)).
- You must have the right to publish anything you did not make ([same section](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)).
- The current terms let GitHub and its affiliates use content on GitHub to train AI models ([Terms of Service, D.4](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)).
- If a private repository is made public, its Actions history and logs become visible too ([repository visibility](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility)).

### File sizes

| Item | Limit |
| --- | --- |
| Upload through the browser | 25 MiB per file ([large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)) |
| Git warning | Above 50 MiB; the push still works ([large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)) |
| Hard block | Above 100 MiB, unless you use Git LFS ([large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)) |
| Whole repository | Under 1 GB is ideal; under 5 GB is strongly recommended ([large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)) |
| One push | 2 GB ([repository limits](https://docs.github.com/en/repositories/creating-and-managing-repositories/repository-limits)) |
| Git LFS file, Free or Pro plan | 2 GB ([Git LFS](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage)) |
| Git LFS free allowance, Free or Pro plan | 10 GiB storage and 10 GiB download bandwidth ([LFS billing](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)) |

Other people's LFS downloads use **your** bandwidth ([LFS billing](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)). For large files that do not need version tracking, such as trained models or videos, GitHub suggests [releases](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

### Secrets and private data

All from GitHub's [removing sensitive data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) guide:

1. Revoke or change the password or key first. After that, a history rewrite is usually not needed.
2. For things that cannot be changed, such as personal data, rewrite history with `git-filter-repo`.
3. After a push, old commits may survive in clones, forks, cached views and pull requests. Clean up **before** the first public push.

A clean copy in a new repository gives a fresh history. It does not undo what the existing public repository has already shown.

GitHub also helps automatically:

- [Secret scanning](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning) runs free on public repositories.
- [Push protection for users](https://docs.github.com/en/code-security/concepts/secret-security/push-protection) is on by default and blocks pushes of secrets it recognises to public repositories. It can be bypassed.

These tools look for known patterns. Do not rely on them to catch a home Wi-Fi password, an address or a face in a photo.

## 4. Licence choices

### Code and firmware

| Licence | In practice |
| --- | --- |
| [MIT](https://choosealicense.com/licenses/mit/) | Shortest. Anyone can use it, even in closed products, if they keep your notice. The text has no express patent grant |
| [Apache-2.0](https://choosealicense.com/licenses/apache-2.0/) | Same freedom as MIT, plus an express patent grant from contributors. Longer text |
| [GPL-3.0](https://choosealicense.com/licenses/gpl-3.0/) | Anyone who distributes the work or a changed version must share the complete source under the same licence. For consumer products sold with the firmware, it can also require the information needed to install changed firmware |

Apache-2.0 code can go into a GPL-3.0 project, but not the other way round ([Apache Software Foundation](https://www.apache.org/licenses/GPL-compatibility.html)). So any GPL code already in the project limits the choice.

### CAD, wiring and hardware

CERN's licence is written for hardware designs. [Version 2 is current](https://cern-ohl.web.cern.ch/) and has three forms:

| Licence | In practice |
| --- | --- |
| [CERN-OHL-P-2.0](https://choosealicense.com/licenses/cern-ohl-p-2.0/) | Permissive, like Apache-2.0. Keep the notices |
| [CERN-OHL-W-2.0](https://choosealicense.com/licenses/cern-ohl-w-2.0/) | Changes to your part must be shared. A larger machine that only connects to it can stay closed |
| [CERN-OHL-S-2.0](https://choosealicense.com/licenses/cern-ohl-s-2.0/) | Changes, and larger works that use your design, must be shared |

### Using more than one

- This is normal. State clearly which licence covers which part ([choosealicense.com](https://choosealicense.com/non-software/)).
- [CERN's FAQ](https://gitlab.com/ohwr/project/cernohl/-/wikis/faq) treats firmware as software. It suggests Apache-2.0 for permissive software or GPL-3.0-or-later for share-back software, and Creative Commons for manuals.
- Creative Commons [advises against](https://creativecommons.org/faq/) using its licences for software.
- A "non-commercial only" rule is not open source, because the definition does not allow limits on business use ([Open Source Definition, point 6](https://opensource.org/osd)).

| Goal | Code and firmware | CAD and wiring | Guides |
| --- | --- | --- | --- |
| Most people can use it | Apache-2.0 | CERN-OHL-P-2.0 | CC BY 4.0 |
| Changes must be shared back | GPL-3.0-or-later | CERN-OHL-S-2.0 | CC BY-SA 4.0 |

You can only license what you own. Copied code, supplier CAD, datasheets, fonts and images keep their own terms. If a university, employer or teammate has a claim to the work, get their agreement first.

## 5. This repository today

Checked on 2026-12-28. The locked Gen 1 and Gen 2 folder, and file locations from before the reorganisation, were not checked, including in Git history.

- **Visibility:** `shashankjangir/SurGe-090-Smart-snake-robot` is public, with 1 star, 0 forks and no licence.
- **Shared authorship:** the project builds on `bhaveshbanshiwal/Snake_SURGE`, which is also public with no licence. Two teammates have commits there. Each author must agree to a licence.
- **University:** the work came from SURGE 2026 at IIT Delhi. Ask the supervisor whether the institute has a claim or publishing rules.
- **Third-party code:** dashboard effects are marked as adapted from Originkit, Cult UI and 21st.dev. GSAP is bundled under its own licence. Check the terms of each.
- **Third-party CAD:** `cad/ST3215.step` and the Waveshare driver board model look like supplier files. Confirm where they came from and whether they may be shared.
- **Secrets:** no common API key formats were found in the current files under `generations/`. No operator, OTA or camera credential files were found in Gen 3 history. This is not a full all-clear, because of the areas not checked.
- **File sizes:** the largest committed Gen 3 file is about 23 MB. The new `cad/segments_v2/STEP/full_snake.step` is about 52 MB, which is close to GitHub's warning level.
- **Outdated copy:** about 313 Gen 3 and docs entries are changed, deleted or new and not committed.

## 6. Suggested order

1. Get written agreement from the teammates, and ask the supervisor about IIT Delhi's position.
2. Finish the secrets check for the areas listed above, and settle the third-party files.
3. Change any exposed password or key.
4. Choose the licences and mark which folders each covers.
5. Update the README and add LICENSE and CONTRIBUTING file. GitHub's [community checklist](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories) looks for these.
6. Commit and push the current work, then make a first release.
7. Build real use: demos, build guides, issues and outside contributors.
8. Apply to OpenAI when there is something to show, or earlier if you accept a likely no.

## Not verified

- The September 2026 renewal and the 10,000-grant figure. I saw them only as search-result text from X.
- The exact launch day of Codex for Open Source. OpenAI's 6 March 2026 post gives only "recently".
- Whether the older Codex Open Source Fund still makes separate grants.
- How many applications OpenAI accepts, how long it takes, or whether any small new project has been accepted.
- Whether later steps of the OpenAI form ask for more. Only the visible page was read; nothing was submitted.
- The owner's country, age, student status and GitHub account age. Several programmes depend on them.
- GNU's own website refused automated reading, so the GPL-3.0 points come from the licence text on choosealicense.com.
