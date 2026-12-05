# Attribution and modifications

7KL Audiobook TTS is an independent GUI and audiobook production application, not an official IMS-Toucan release or an endorsement by the University of Stuttgart.

Engine: [IMS-Toucan](https://github.com/DigitalPhonetics/IMS-Toucan), pinned revision `3cc2094d9c7123336eda7e299ac0bc90319ca9ff`. Original copyright: most PyTorch modules © 2017 Johns Hopkins University (Shinji Watanabe); other upstream code © 2021 University of Stuttgart (Florian Lux), as stated in the upstream LICENSE. Upstream is Apache-2.0. The builder fetches the complete original source with its LICENSE, README, acknowledgements and citations intact. No upstream file is edited on disk by this project. Runtime compatibility overrides in worker.py are part of the wrapper, not changes to the upstream source.

New wrapper files: GPL-3.0-only, chosen for compatibility with GPL-licensed PyQt5; upstream Apache-2.0 components remain under their original license. Modified wrapper features include installer fixes, rebranding, GUI changes, audiobook project tools, editing, review, publishing, backups and tests. See CHANGELOG.md and THIRD_PARTY.md.

Official model repository: https://huggingface.co/Flux9665/ToucanTTS (Apache-2.0 per repository card; check specific assets and auxiliary model terms). Model files are fetched separately, not redistributed here.

No original attribution or citation is removed by the new name. Use only source books and reference recordings for which you have the necessary rights and permission.
