# NeoTraining

Compatibility patches for Training Skill Plus, separate from NeoUtils.

Original Training Skill Plus mod: aat (Nexus upload by Dhamon, last listed update 12 October 2019). [Original mod](https://www.nexusmods.com/neoscavenger/mods/12?tab=logs). The community circulated TrainingMod v1.3 in 2024; its exact original release date is unverified.

## NSE 7.4.8 / 7.4.7 compatibility patch

This repository contains **patch logic only**. You must supply your own installed copy of NEO Scavenger, NSE and the original TrainingMod. No original mod archives, game files, narrative text or assets are redistributed.

1. Close the game and back up your game files and saves. Never change the namespace or mod order in a save in progress without a tested save migration.
2. Install your own TrainingMod files in `Mods/NeoScavExtended/TrainingMod/` beneath the NSE game directory. If your existing TrainingMod has a different namespace, this patch refuses the install rather than silently renumbering it.
3. Install Python 3.10 or later if needed. Download the script from this repository. In PowerShell, use:

   ```powershell
   py -3 install_neotraining.py "C:\Games\NEO Scavenger"
   py -3 install_neotraining.py "C:\Games\NEO Scavenger" --apply
   ```

   The first command is a dry run. The second applies changes after validation. Use your actual game directory. Re-running an already applied patch makes no additional changes. Backups and a changes manifest are written to a timestamped NeoTraining-backup directory inside the selected game directory. To roll back, restore the backed-up files and remove only a newly created metadata file if the manifest marks it as new. The patch never edits executables or Flash save data.

### Changes

- Adds the Training Master and Haggerty Medical School entry points without replacing NSE's existing encounter alternatives, conditions or story text.
- Preserves the existing TRN registration and all TrainingMod row IDs. New registrations go before NSEoverride; installing a new mod into a pre-existing save is not a validated save migration.
- Keeps the official 7.4.8 Saginaw question token and both official encounter 1405 variants.
- Repairs comma-separated thresholds for six known course counters using the semicolon-separated threshold syntax. The existing marker conditions and final thresholds are retained. A variant with a single final threshold is left unchanged.
- Adds NeoUtils-compatible update metadata; NeoUtils can discover the repository and report future releases. This does not automatically install TrainingMod or update the mod without user action.

### Verification status

Dry-run and apply tested against the official 7.4.7 and 7.4.8 archive XML and locally installed TrainingMod variants; both were idempotent and preserved unrelated records. A conflicting entry point was rejected with no writes. All 1,046 checked TrainingMod references had the same resolution status in both NSE versions; no new unresolved references were introduced. Existing debug sentinel references remain unchanged. The official 7.4.8 duplicate encounter ID 1405 is retained in its original order.

Full in-game 7.4.8 course completion, medical employment and existing-save migration have not yet been exercised. This is a **data compatibility preview**, not a claim of complete gameplay validation.

Redistribution: this is independently authored patch code. Confirm original author permissions before distributing a full modified TrainingMod.
