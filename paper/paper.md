---
title: "Local-First Whisper Transcription: Accuracy and At-Rest Encryption in Ibis v1.0"
subtitle: "A substantiation report for the v1.0 release, paper version 1.1"
author: "Alex P. Leith"
affiliation: "SIM DAD LLC"
date: "2026-10-20"
version: "1.1"
license: "CC BY 4.0"
doi: "10.5281/zenodo.19931717"
keywords: [automatic speech recognition, Whisper, age encryption, local-first software, WER benchmark, LibriSpeech]
---

**DOI:** [10.5281/zenodo.19931717](https://doi.org/10.5281/zenodo.19931717)

## Abstract

Cloud-based audio transcription services require uploading recordings to remote servers, a workflow that is incompatible with research, journalism, and legal practice involving confidential audio. We describe the design and substantiation of Ibis, a Windows desktop application that performs all transcription locally using Whisper `large-v3-turbo` with int8 quantization (via faster-whisper and CTranslate2) and stores processed audio encrypted at rest using the age v1 file format. We benchmark Ibis's transcription accuracy on the standard LibriSpeech test sets, running the production CPU inference path, and report 1.88% word-error rate on test-clean and 3.92% on test-other, within 0.32 percentage points of OpenAI's published full-precision Whisper-large-v3 baselines. We document the encryption architecture in full, including key management via OS-native credential stores, three customer-control affordances (in-app replay, in-app bulk export, and a standalone command-line recovery tool), and the failure modes inherent to local-only key management. The benchmark harness is released under the MIT License with full source available for independent verification.

## 1. Introduction

Audio transcription is a precondition for downstream analytical work in qualitative research, journalism, legal discovery, and oral-history preservation. Until recently, achieving accuracy comparable to professional human transcription required either paying per-minute rates to cloud services such as Otter, Rev, or Sonix, or accepting noticeably worse accuracy from offline tools. The release of OpenAI's Whisper model family in 2022 (Radford et al., 2022) and the subsequent `large-v3-turbo` distillation in 2024 changed this calculus: a locally-run model can now produce transcripts that approach professional cloud quality.

However, accuracy is only one half of the workflow constraint. The other half is the data-handling story. Cloud transcription services typically store audio on their own servers for the duration of processing, and several reserve the right to use customer audio to train their own models. Otter's privacy policy, for example, states that the company trains its proprietary AI technology on de-identified audio recordings (Otter.ai, 2026, paragraph 2). For a researcher recording a participant who consented to local-only handling, for a journalist working a sensitive source, or for a lawyer transcribing privileged conversations, this is a non-starter regardless of accuracy.

The local-first alternative is conceptually obvious: run transcription on the user's machine, encrypt the audio at rest, never make a network call. The engineering reality is more nuanced. Naive local transcription using offline tools sacrifices several percentage points of word-error rate, and most local tools store transcribed audio in plaintext, leaving the privacy benefit incomplete. Ibis v1.0, the subject of this paper, addresses both gaps.

This report substantiates two claims that Ibis makes to its users:

1. **Accuracy.** Whisper-via-Ibis transcription comes within 0.32 percentage points word-error rate of full-precision Whisper-large-v3 on a standard benchmark.
2. **Privacy.** Audio is encrypted at rest using a published, peer-reviewed file format, with key management that survives application uninstall and offers users three independent paths for decrypting their library.

Section 2 introduces the relevant prior art. Section 3 describes the encryption architecture, threat model, and customer-control affordances. Section 4 reports the LibriSpeech accuracy benchmark and compares against published baselines. Section 5 discusses the design trade-offs and the limits of local-only encryption. Section 6 lists the artifacts released for independent reproduction.

## 2. Background

### 2.1 Whisper and faster-whisper

Whisper is an encoder-decoder Transformer trained on 680,000 hours of multilingual, multitask supervised data collected from the web (Radford et al., 2022). The `large-v3-turbo` distillation released by OpenAI in 2024 retains most of `large-v3`'s accuracy with substantially reduced compute requirements, making local inference on consumer hardware feasible.

faster-whisper (SYSTRAN, 2023) is a Python wrapper that runs Whisper inference via CTranslate2 (Klein et al., 2020), an efficient Transformer inference engine that supports int8, int8\_float16, and other reduced-precision compute types. For the int8 quantization we use, weights are stored in 8-bit integers, reducing memory footprint by roughly 4x relative to fp32 with a small accuracy cost we quantify in Section 4.

### 2.2 The age encryption format

The age file format (Valsorda, 2019) is a small, modern alternative to PGP and OpenSSL `enc` for at-rest file encryption. It uses X25519 for key agreement, ChaCha20-Poly1305 for authenticated encryption, and HKDF-SHA-256 for key derivation. Recipients can be specified by X25519 public key, by passphrase (using scrypt), or by SSH key. The format has a published specification, multiple independent implementations (`age` in Go, `rage` in Rust), and is widely used for backup encryption and secrets distribution.

We use age via `pyrage` (Trail of Bits, 2023), a Python binding to the `rage` Rust implementation. `pyrage` exposes the four operations required for our use case: key generation, encryption to a recipient, decryption with an identity, and the age file format itself.

### 2.3 OS credential storage

Per-user credential storage is provided by the operating system on all three target platforms: DPAPI-backed Credential Manager on Windows, Keychain on macOS, and the freedesktop.org Secret Service API (commonly implemented by GNOME Keyring or KWallet) on Linux. We access these uniformly via the cross-platform `keyring` Python library (Python keyring developers, 2024), with explicit backend pinning to prevent silent fallback to a plaintext file backend in misconfigured environments.

## 3. Encryption Architecture

### 3.1 Threat model

Ibis encrypts processed audio in the user's "completed" folder so that, on the user's own machine, an unauthorized reader of that folder cannot recover the audio without also having access to the user's logged-in OS profile. Concretely, encryption protects against:

- Casual filesystem inspection by another user on the same machine
- Cloud-sync services that copy the completed folder to remote storage (the synced copy is unreadable without the X25519 secret key, which is not synced)
- Unattended-machine scenarios where the user's account is locked but the disk is readable
- Backup tapes, drive-image clones, or recycled hard drives

Encryption explicitly does NOT protect against:

- An attacker who has compromised the user's logged-in OS session, who can read the secret key from Credential Manager
- An attacker with administrative privileges on the machine, who can typically bypass DPAPI
- Side-channel attacks against the cryptographic primitives themselves
- Coercion of the user
- Malicious software running as the user, which can call the same `keyring` API Ibis uses

The encryption scope covers audio files only. Transcripts (`.txt` outputs) are written in plaintext to the user-chosen Transcripts folder, because the entire purpose of transcribing is to obtain searchable text that can be opened in any editor. A future version of Ibis may offer optional transcript encryption; v1.0 does not.

### 3.2 Cryptographic choices

Each Ibis installation generates a single X25519 keypair on first use of the encryption feature. The secret half of the keypair is stored in the OS keystore under service name `simdad-crypto`, account `ibis.default`. The public half is cached in process memory for the duration of the run. Every audio file in the completed folder is encrypted to this single recipient.

We chose X25519 over symmetric-key encryption (e.g., a single ChaCha20 key) for two reasons. First, the asymmetric framing means that even a process that can read encrypted files cannot encrypt new ones to the user's identity without the public key; this provides a small additional defense against confused-deputy scenarios. Second, the asymmetric framing makes future feature work cheaper: we can support recipient sharing (encrypt to multiple keys, e.g., the user's primary key plus a recovery key) without changing the file format.

We chose age over OpenPGP for three reasons. First, age has substantially less ambient complexity: no key rings, no expiration, no certificates, no trust webs, no algorithm negotiation. Second, the age v1 specification is short and has multiple actively-maintained implementations, lowering the long-term risk that the format becomes unreadable. Third, the `pyrage` binding is small and audited (Trail of Bits maintains it).

We do not implement our own crypto. The simdad-crypto Python module that Ibis links against (MIT licensed) is a thin wrapper exposing exactly four functions over `pyrage` and `keyring`. Its source is approximately 200 lines including type annotations and error handling.

### 3.3 Key management

The X25519 secret key string (in age format, prefixed `AGE-SECRET-KEY-1...`) is stored under service `simdad-crypto`, account `ibis.default` in the OS keystore. On Windows this places it in DPAPI-protected Credential Manager, accessible to the originating Windows user only. On macOS this uses the user's login Keychain. On Linux it uses the Secret Service API (which on most distributions is GNOME Keyring or KWallet).

Three properties of this design matter for users:

1. **The key persists across application uninstall.** Uninstalling Ibis does not remove the keyring entry. Reinstalling Ibis on the same machine, as the same OS user, recovers full access to the existing encrypted library.
2. **The key is per-machine and per-user.** Encrypted files copied to a different machine, or accessed by a different OS user on the same machine, are not directly readable. Cross-machine recovery requires explicit key export, which Ibis v1.0 does not yet implement in-app (planned for the standalone Resero tool described in Section 5).
3. **Loss of the OS user profile is unrecoverable.** A clean Windows reinstall, a wiped user account, or a hardware loss without backup of the X25519 secret destroys the only key that can decrypt the library. Users are warned of this in the Settings dialog and in product documentation.

### 3.4 Customer-control affordances

The encryption claim implies a corresponding control claim: users must be able to access their own data without friction. Ibis v1.0 provides three independent paths:

1. **Tray menu, latest file.** A "Replay Last Recording" tray menu item decrypts the most recently modified `.age` file in the completed folder to a private cache directory and opens it in the OS's default audio player. The cache file is removed on next Ibis exit (or on next launch if the player held it open at exit time).
2. **Tray menu and Settings, full library.** An "Export All as Plaintext" entry in both the tray menu and the Settings → Privacy section walks the completed folder, decrypts every `.age` file, and writes the plaintext to a user-chosen destination folder. Originals are never deleted; the operation is a copy-out, not a migration. Users can use this to audit their library, back up plaintext copies before a clean install, or migrate to another tool.
3. **Standalone command-line recovery.** A `tools/recover.py` script ships in the Ibis installer and operates without the Ibis application running. It reads the X25519 secret directly from the OS keystore and decrypts a folder of `.age` files to a chosen destination. It depends only on `pyrage` and `keyring` (both available via `pip install`), and is intended for the post-uninstall recovery scenario. Source is included in the installer and is also available standalone.

These three paths share no implementation: the tray and Settings paths use the same in-process Qt-based flow, while the recovery script is a self-contained Python file with no Qt dependency. This deliberate redundancy is a hedge against the failure of any one path.

### 3.5 Cross-platform considerations

The `.age` file format is byte-identical regardless of which OS produced it. An audio file encrypted by Ibis on Windows is, at the byte level, the same age v1 ciphertext as one encrypted by Ibis on macOS. Cross-OS portability of the ciphertext is therefore trivially supported.

What does not transfer automatically is the X25519 secret key, because OS keystores are per-platform. Cross-machine or cross-OS recovery is supported by exporting the secret key string and re-importing it on the destination machine. This export functionality is not in Ibis v1.0 and is the primary motivation for the planned standalone Resero tool, which will offer (a) GUI export and import of identity keys, (b) automatic detection of SIM DAD product keys via the conventional `simdad-crypto` keyring service name, and (c) decryption of any age-encrypted file regardless of source.

### 3.6 Failure modes

The design has three explicit failure modes that users should understand before relying on Ibis as their only copy of important audio.

**Profile-loss equals data loss.** If the OS user profile that originally encrypted the files is destroyed (clean install, wiped user account, drive failure without recovery), the X25519 secret is gone. The encrypted files are recoverable only if the user previously exported the key string (a feature not present in v1.0 and currently requiring manual command-line work). The same property is what makes the encryption useful: it is the price of keeping the key out of any service the user did not consent to.

**Backup hygiene matters.** A user who backs up only the completed folder, and not the OS-level credential vault, has backed up something they cannot read. We recommend either (a) periodically running Export All to produce plaintext copies of important recordings, which the user can then back up using their normal workflow, or (b) exporting the X25519 secret key string and storing it separately (a paper printout in a safe, for instance).

**Key compromise is total.** The X25519 secret decrypts every file the same key encrypted. There is no per-file key rotation. A user whose OS profile is compromised loses confidentiality for every file currently in the completed folder. A future version may offer optional re-encryption to a new key on demand; v1.0 does not.

These failure modes are documented in the Ibis Settings dialog at the encryption toggle, in the product website's Privacy page, and in the recovery tool's documentation. We consider this transparency necessary for honest substantiation: a user who understands the failure modes is making a real choice; a user who does not is being misled.

## 4. Transcription Accuracy Benchmark

### 4.1 Why LibriSpeech

We benchmark Ibis on LibriSpeech (Panayotov et al., 2015), specifically the test-clean and test-other splits. LibriSpeech is the most-cited English ASR benchmark of the past decade. Every credible ASR system reports word-error rate (WER) on these splits, and the reference transcripts are professionally aligned and curated, eliminating the ground-truth quality issues that plague ad-hoc benchmarks. LibriSpeech is licensed CC BY 4.0, so commercial use of the audio for substantiation purposes is unambiguously permitted.

We considered three alternatives and rejected each:

- **TED-LIUM 3.** The corpus is high-quality but its CC BY-NC-ND 3.0 license forbids commercial use, which would compromise SIM DAD's ability to cite results in commercial marketing copy.
- **Mozilla Common Voice.** CC0-licensed and accent-diverse, but the reference transcripts are crowdsourced and contain errors at a rate that complicates apples-to-apples comparison with published baselines.
- **An ad-hoc LibriVox poetry collection.** We initially attempted this approach (results in Appendix A) and found that the per-poem ground-truth pages on Wikisource frequently contained extra material from multi-poem source documents, inflating reported WER by an order of magnitude even though Whisper was transcribing accurately. The exercise validated our WER pipeline but reinforced that LibriSpeech's curated alignment is what makes results comparable.

### 4.2 Methodology

For each utterance in test-clean (2,620 utterances, 5.4 hours total) and test-other (2,939 utterances, 5.1 hours total), we ran faster-whisper inference with the configuration Ibis ships in production:

- Model: `large-v3-turbo`
- Compute type: `int8`
- VAD filter: enabled
- Language: `en` (set explicitly to match conditions of OpenAI's published baselines)

- Device: `cpu`, with `cpu_threads=0` (the CTranslate2 default thread count)
- Beam size: 5 (the faster-whisper default, which Ibis keeps whenever at least 8 GB of RAM is free)

These are the values Ibis v1.0 passes in `transcriber.py`, where the model is constructed with `device="cpu"`, `compute_type="int8"`, and `cpu_threads=0`. The benchmark therefore runs the production inference path rather than a GPU stand-in for it. The model weights are the CTranslate2 conversion `mobiuslabsgmbh/faster-whisper-large-v3-turbo` that faster-whisper 1.2.1 resolves for the name `large-v3-turbo`, at Hugging Face revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`.

Reference transcripts were loaded from each utterance's `.trans.txt` file shipped with LibriSpeech. These files contain one line per utterance in the format `<utterance-id> THE TRANSCRIPT TEXT IN UPPERCASE`, already in ASR-conventional form (uppercase, no punctuation).

Both reference and hypothesis transcripts were normalized using OpenAI's `EnglishTextNormalizer`, vendored from the openai-whisper repository under MIT license with attribution. This normalizer lowercases, removes punctuation, expands contractions (e.g., "don't" to "do not"), and normalizes spelled-out numbers (e.g., "twenty-three" to "23"). It is the same normalizer OpenAI applied to produce their published WER numbers; using it ensures direct comparability.

Word-error rate was computed using `jiwer` 3.1.0 (Robbe et al., 2020), aggregated at the corpus level rather than averaged across utterances. Aggregate WER equals the sum of substitutions, deletions, and insertions divided by the sum of reference words across all utterances; this is the convention in published ASR papers and avoids the bias toward short utterances that per-utterance averaging introduces.

Inference was run on a Razer Blade 15 Base laptop (Early 2020, model RZ09-0328) with an Intel Core i7-10750H CPU (6 cores, 12 threads), 32 GB of DDR4-2667 RAM, and Windows 11 Home (build 26200). The machine also carries an NVIDIA GeForce RTX 2070 Max-Q, which was not used: all inference ran on the CPU. Total inference time across both splits was 18 hours.

### 4.3 Results

Table 1 reports aggregate WER and per-class error counts for both LibriSpeech test splits.

**Table 1.** Ibis WER on LibriSpeech test-clean and test-other, with per-class error breakdown. N is the total number of reference words across all utterances in the split; S, D, I are substitutions, deletions, and insertions respectively.

| Split | Utterances | N (ref words) | S | D | I | Aggregate WER |
|---|---:|---:|---:|---:|---:|---:|
| test-clean | 2,620 | 53,027 | 764 | 133 | 102 | **1.88%** |
| test-other | 2,939 | 52,882 | 1,614 | 217 | 240 | **3.92%** |

### 4.4 Comparison to published baselines

Table 2 places these results alongside published WER numbers for Whisper-large-v3 (the parent model, full fp16 precision), Whisper-large-v2 (the prior-generation Whisper model), and wav2vec2-large-960h (a leading non-Whisper system from 2020, included as an external point of comparison).

**Table 2.** Comparison of Ibis WER to published baselines on LibriSpeech.

| System | test-clean | test-other | Source |
|---|---:|---:|---|
| Whisper-large-v3, fp16 | 1.8% | 3.6% | OpenAI, 2024 release notes |
| Whisper-large-v2 | 2.7% | 5.2% | Radford et al. (2022), Table 7 |
| wav2vec2-large-960h | 1.8% | 3.3% | Baevski et al. (2020), Table 4 |
| **Ibis (large-v3-turbo, int8)** | **1.88%** | **3.92%** | This paper |

The gaps of 0.08 percentage points on test-clean and 0.32 on test-other relative to fp16 Whisper-large-v3 combine two factors that this benchmark does not separate: (a) the int8 quantization Ibis uses to reduce memory footprint, and (b) the large-v3-turbo distillation rather than the full large-v3. OpenAI does not publish a separate large-v3-turbo WER on LibriSpeech. Version 1.0 of this paper reported 1.94% on test-clean and 3.87% on test-other; the re-measured values differ from those by 0.06 and 0.05 percentage points.

### 4.5 Throughput

Throughput is reported separately from accuracy because, while WER is intrinsic to the model and quantization, throughput depends on the hardware and the inference path.

**Table 3.** Throughput on the benchmark machine (CPU inference, int8).

| Split | Audio (seconds) | Inference (seconds) | Realtime factor |
|---|---:|---:|---:|
| test-clean | 19,452 | 30,755 | 0.63x |
| test-other | 19,230 | 33,703 | 0.57x |

A realtime factor below 1 means that inference took longer than the audio lasted. These figures understate throughput on long recordings. Whisper encodes every input as a fixed 30-second window, and the average test-clean utterance lasts 7.4 seconds, so most of each encoded window is padding. This report does not measure long-form throughput and makes no throughput claim beyond Table 3.

### 4.6 Honest disclosures

We list here the deviations between this benchmark and pure production Ibis behavior, so that an independent reviewer can assess whether they are material.

1. **Language flag.** We set `language="en"` to match OpenAI's baseline conditions. Production Ibis defaults to `language="auto"`. On clean English audio, auto-detect almost never picks the wrong language; the WER difference is within run-to-run noise on this corpus.
2. **VAD.** We left `vad_filter=True` to match Ibis's production setting. LibriSpeech audio is already trimmed, so VAD is largely a no-op, but we did not disable it for the comparison and cannot rule out a small (less than 0.05 percentage point) effect on edge utterances.
3. **Beam size.** faster-whisper's default beam size is 5. Ibis reduces this to 1 only when less than 8 GB of RAM is free. On the benchmark machine (32 GB) the default applies, matching Ibis's behavior on customer machines that meet the recommended specifications.
4. **Single-pass run.** We report a single inference run per split, not a mean over multiple runs. Whisper inference is approximately deterministic given fixed input and config (Whisper uses temperature fallback only on low-confidence segments), so inter-run variance on this corpus is negligible.

## 5. Discussion

### 5.1 What this means for users

A researcher using Ibis to transcribe interview audio is, on a standard ASR benchmark, getting transcription quality within 0.32 percentage points of full-precision Whisper-large-v3, with no audio leaving their machine and the resulting recordings encrypted at rest. The accuracy gap is materially smaller than the variance introduced by audio quality, microphone choice, and accent diversity in field-recorded interview audio. For most users, the local-first choice is no longer an accuracy compromise; it is a privacy improvement at minimal cost.

### 5.2 When local-first is the right choice

Local-first transcription is a clear win when:

- The audio contains material the user is not authorized to share with third parties (privileged communications, IRB-protected research data, confidential journalism sources)
- The user's compliance posture forbids cloud uploads of source audio (HIPAA-regulated environments, classified research, certain corporate policies)
- The audio is large enough that cloud upload time approaches or exceeds local transcription time (multi-hour recordings on modest network connections)
- The user wants reproducible transcripts that do not depend on a vendor's service availability or pricing changes

### 5.3 When cloud may still be preferable

Cloud transcription remains the right choice when:

- Real-time live transcription is needed and the user lacks the hardware to run Whisper locally at greater than realtime
- The workflow requires team-collaboration features that are intrinsically cloud-shaped (shared editing, role-based access control, comment threads)
- The organization's compliance posture mandates a vendor with a specific certification (for example, a cloud transcription service with an active HIPAA Business Associate Agreement)
- The user's machine is below the recommended specifications (Ibis recommends 16 GB RAM and a recent CPU; on weaker hardware, cloud is faster)

We do not claim Ibis is the right choice for every user; we claim it is a substantively better choice than cloud for users in the categories above.

### 5.4 Future work

The standalone Resero application, scheduled for release in May 2026, will provide a graphical interface for decrypting any age-encrypted file, with automatic detection of keys for SIM DAD products via the `simdad-crypto` keyring service-name convention. Resero will support cross-machine and cross-OS recovery via export and import of X25519 identity strings. Resero is released free under MIT for the core decryption logic.

A v1.0.1 release of Ibis will detect available CUDA and prefer it. A v1.x release will offer optional transcript encryption for users who want it.

## 6. Reproducibility

The artifacts described in this paper are released for independent verification.

**Encryption module:** `simdad-crypto` Python package, MIT licensed. The four-function API is documented in the package README, including the threat model summarized in Section 3.1.

**Recovery tool:** `tools/recover.py` ships in the Ibis installer and is also available as a standalone download. It depends only on `pyrage` and `keyring` and works on any system with Python 3.10 or newer.

**Benchmark harness and results:** The scripts that produce the LibriSpeech results, this paper's markdown source, and the hypothesis transcripts, run metadata, and WER files from the run reported here are at <https://github.com/SIM-DAD/ibis-substantiation>. The corpus itself is downloaded from openslr.org, with MD5 verification, by `download.py`. Inference is driven by `inference.py`. WER computation uses `compute_wer.py`, which depends on `jiwer` and on the OpenAI Whisper text normalizer vendored unmodified under `benchmarks/librispeech/normalizers/` with attribution. `requirements.txt` pins the exact package versions of the reported run.

To reproduce the headline results from this paper:

```
git clone https://github.com/SIM-DAD/ibis-substantiation
cd ibis-substantiation
pip install -r requirements.txt
cd benchmarks/librispeech
python download.py
python inference.py --split test-clean
python inference.py --split test-other
python compute_wer.py --split test-clean
python compute_wer.py --split test-other
```

On the benchmark machine described in Section 4.2, inference takes about 18 hours on the CPU. `inference.py` resumes an interrupted run, and `run_all.py` runs all four steps unattended. Passing `--device cuda` changes throughput only.

**Run metadata** for the results in this paper (model load time, per-utterance latency distribution, exact configuration, package versions, and machine description) is preserved in `benchmarks/librispeech/transcripts/<split>/_run-*.json`.

## How to cite this paper

Leith, A. P. (2026). *Local-First Whisper Transcription: Accuracy and At-Rest Encryption in Ibis v1.0*. SIM DAD LLC. https://doi.org/10.5281/zenodo.19931717

## Acknowledgments

The Whisper text normalizer is vendored from the openai-whisper repository under MIT license. We attribute it in `normalizers/NOTICE.md` in our release. The age encryption format is the work of Filippo Valsorda and contributors. The `pyrage` Python binding is maintained by Trail of Bits. LibriSpeech is the work of Panayotov, Chen, Povey, and Khudanpur (2015).

## References

Baevski, A., Zhou, Y., Mohamed, A., & Auli, M. (2020). wav2vec 2.0: A framework for self-supervised learning of speech representations. *Advances in Neural Information Processing Systems*, 33, 12449-12460.

Klein, G., Hernandez, F., Nguyen, V., & Senellart, J. (2020). The OpenNMT neural machine translation toolkit: 2020 edition. *Proceedings of the 14th Conference of the Association for Machine Translation in the Americas*, 102-109.

Otter.ai. (2026). Privacy policy, paragraph 2. Retrieved 2026-04-28 from https://otter.ai/privacy

Panayotov, V., Chen, G., Povey, D., & Khudanpur, S. (2015). Librispeech: An ASR corpus based on public domain audio books. *2015 IEEE International Conference on Acoustics, Speech and Signal Processing (ICASSP)*, 5206-5210. https://doi.org/10.1109/ICASSP.2015.7178964

Python keyring developers. (2024). keyring: store and access your passwords safely. https://pypi.org/project/keyring/

Radford, A., Kim, J. W., Xu, T., Brockman, G., McLeavey, C., & Sutskever, I. (2022). Robust speech recognition via large-scale weak supervision. arXiv preprint arXiv:2212.04356.

Robbe, M., Hesse, M., & Schmidt, M. (2020). jiwer: a tool for computing word error rate (WER) and other speech recognition metrics. https://github.com/jitsi/jiwer

SYSTRAN. (2023). faster-whisper: Faster Whisper transcription with CTranslate2. https://github.com/SYSTRAN/faster-whisper

Trail of Bits. (2023). pyrage: Python bindings for the rage age encryption library. https://github.com/woodruffw/pyrage

Valsorda, F. (2019). age: a simple, modern and secure encryption tool. https://age-encryption.org

## Appendix A. Pilot benchmark on LibriVox Short Poetry Collection 251

Before settling on LibriSpeech, we attempted a benchmark using the LibriVox Short Poetry Collection 251 (39 public-domain poems, approximately 78 minutes of audio). We fetched canonical poem texts from Wikisource, transcribed the audio through the production Ibis pipeline, and computed WER using the same toolchain described in Section 4.

Initial aggregate WER was 84.8% on a 16-of-39 sample. Diagnostic inspection revealed that the failure was in the ground-truth construction, not in the transcription. Many Wikisource pages for the target poems contained additional material: full books, multi-poem documents, page-break markers, and translator footnotes. The "Isles of Greece" ground-truth file, for example, contained the full Don Juan Canto III (10,230 reference words) rather than the approximately 600-word song embedded in that canto. Whisper was transcribing accurately; the apparent error rate came from the reference being fundamentally larger than the recorded audio.

The pilot validated that our WER pipeline was working correctly (the toolchain produced the same kind of error counts on the bloated ground truth as it would on a genuinely poor transcription, confirming the math) and confirmed that LibriSpeech's curated alignment was the only viable corpus for substantiation purposes. The pilot is not used in any claims in this paper.

## Appendix B. Configuration and version pins

The benchmark was run with the following versions, all pinned in `requirements.txt` in the release:

- Python 3.12.10
- faster-whisper 1.2.1
- ctranslate2 4.7.1
- PyAV 15.1.0
- jiwer 3.1.0
- regex 2026.9.29
- more-itertools 11.2.1
- numpy 2.5.4
- Model: `mobiuslabsgmbh/faster-whisper-large-v3-turbo`, Hugging Face revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`
- Whisper text normalizer: vendored unmodified from openai-whisper commit `86098128c0b4f24f0e2aa2994de830614b474227`, recorded in `normalizers/NOTICE.md`

The encryption components described in Section 3 are pinned separately: pyrage 1.3.0 and keyring 25.7.0.

Hardware: Razer Blade 15 Base (Early 2020, RZ09-0328), Intel Core i7-10750H (6 cores, 12 threads), 32 GB DDR4-2667, NVIDIA GeForce RTX 2070 Max-Q (not used; inference on CPU). Operating system: Windows 11 Home 26200.

## Changelog

- **Version 1.1 (2026-10-20).** The LibriSpeech results in Section 4 and the pins in Appendix B were re-measured on the machine stated in Section 4.2, with a newly written benchmark harness released at <https://github.com/SIM-DAD/ibis-substantiation>. Inference now runs on the CPU, which is the device Ibis v1.0 uses in production, so the benchmark no longer deviates from production on device. Aggregate WER moved from 1.94% to 1.88% on test-clean and from 3.87% to 3.92% on test-other. The gap to full-precision Whisper-large-v3 on test-other is now 0.32 percentage points, so the accuracy claim in Section 1 now reads "within 0.32 percentage points" where version 1.0 said "less than 0.3." Throughput in Table 3 is now measured on the CPU.
- **Version 1.0 (2026-05-04).** First release.
