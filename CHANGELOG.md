# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project aims to follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.22.0](https://github.com/obris-dev/openmagpie/compare/v0.21.0...v0.22.0) (2027-01-02)


### ✨ Features

* a filter or Extract step can run on a chosen LLM connection ([#302](https://github.com/obris-dev/openmagpie/issues/302)) ([3aae955](https://github.com/obris-dev/openmagpie/commit/3aae95558628f5932c22000d62a1c5e3e65d2608))
* a Slack step can post to a person ([#316](https://github.com/obris-dev/openmagpie/issues/316)) ([1c3720e](https://github.com/obris-dev/openmagpie/commit/1c3720ececaffe34cd936cf2393257f40e9da5ae))
* a watch step that posts each match to a Slack channel ([#311](https://github.com/obris-dev/openmagpie/issues/311)) ([353c521](https://github.com/obris-dev/openmagpie/commit/353c521087ed780b7f53afcbb4bb98bc555a54ed))
* add and edit a Slack step in the web ([#317](https://github.com/obris-dev/openmagpie/issues/317)) ([b35d258](https://github.com/obris-dev/openmagpie/commit/b35d258b578156de8928cfadc3a02cfabb5bf7bb))
* an account keeps several LLM connections, one the default ([#299](https://github.com/obris-dev/openmagpie/issues/299)) ([d341469](https://github.com/obris-dev/openmagpie/commit/d3414690f0df0356fc1f439b129ee7beb5d067f9))
* connect Slack workspaces with a bot token ([#309](https://github.com/obris-dev/openmagpie/issues/309)) ([d8410dc](https://github.com/obris-dev/openmagpie/commit/d8410dc7038cf90058b38dc2ec4192267ceb7f80))
* each account's LLM is a connection it can change ([#294](https://github.com/obris-dev/openmagpie/issues/294)) ([c3b2d2d](https://github.com/obris-dev/openmagpie/commit/c3b2d2d90bf4c843ab55aa2920367708671bcc4b))
* magpie connection creates, edits and checks LLM connections, and magpie llm list shows what a step can run on ([#301](https://github.com/obris-dev/openmagpie/issues/301)) ([98f7577](https://github.com/obris-dev/openmagpie/commit/98f7577e0662873171784e33ecac563839397729))
* manage LLM connections in Settings ([#303](https://github.com/obris-dev/openmagpie/issues/303)) ([3001b2e](https://github.com/obris-dev/openmagpie/commit/3001b2e17eb0bcbf2ed1145d7fbbdbd5955ec43f))
* manage Slack connections in Settings ([#310](https://github.com/obris-dev/openmagpie/issues/310)) ([b07da5c](https://github.com/obris-dev/openmagpie/commit/b07da5c00fd526f676747b115ed1c1a323597149))
* offer the address an LLM answers at when a check can't reach it ([#307](https://github.com/obris-dev/openmagpie/issues/307)) ([76a5b7e](https://github.com/obris-dev/openmagpie/commit/76a5b7e4862aa3fbc755f2b47a5cfb630174774e))
* pick a step's model from every LLM connection ([#304](https://github.com/obris-dev/openmagpie/issues/304)) ([0fa6540](https://github.com/obris-dev/openmagpie/commit/0fa6540bbf8d6939e1623dd570bba43caff927e3))
* reach an LLM on this machine at localhost ([#306](https://github.com/obris-dev/openmagpie/issues/306)) ([5adbd12](https://github.com/obris-dev/openmagpie/commit/5adbd122002e8ce663af5c8514ac10d79f7ff601))
* setup checks the LLM with core's check and offers where it answers ([#308](https://github.com/obris-dev/openmagpie/issues/308)) ([c44b46e](https://github.com/obris-dev/openmagpie/commit/c44b46e94beb49d3ae9af74687623d2827a3771c))
* the Model picker shows each LLM's last-checked status without waiting on it ([#300](https://github.com/obris-dev/openmagpie/issues/300)) ([6d541e7](https://github.com/obris-dev/openmagpie/commit/6d541e7ff73c8e9d7f61d9cdb21ddf0029b72fb4))
* the website gives the install command in place of the waitlist ([#290](https://github.com/obris-dev/openmagpie/issues/290)) ([49764f1](https://github.com/obris-dev/openmagpie/commit/49764f123dec68c17f5e95dc2e34027350ed5f2d))


### 🐛 Bug Fixes

* check an Anthropic LLM connection, and say why an LLM refused a check ([#305](https://github.com/obris-dev/openmagpie/issues/305)) ([bf8a841](https://github.com/obris-dev/openmagpie/commit/bf8a84118e5ea45d89f1f640b18ca2cd9ac69afd))

## [0.21.0](https://github.com/obris-dev/openmagpie/compare/v0.20.0...v0.21.0) (2026-12-27)


### ✨ Features

* a self-hosted install reports that it finished, in its anonymous usage telemetry ([#288](https://github.com/obris-dev/openmagpie/issues/288)) ([40028b2](https://github.com/obris-dev/openmagpie/commit/40028b22110c5831f8ca7ac0cb13e597c2819db9))


### 🐛 Bug Fixes

* magpie-admin versions lists the newer releases only when there are several ([#283](https://github.com/obris-dev/openmagpie/issues/283)) ([4d72e98](https://github.com/obris-dev/openmagpie/commit/4d72e983a600a97759b85587a8731b2048a0cd8f))
* the CLI saves its sign-in when its home folder doesn't exist yet, and a self-hosted install starts faster ([#287](https://github.com/obris-dev/openmagpie/issues/287)) ([8c287fe](https://github.com/obris-dev/openmagpie/commit/8c287fe58274ca06948b91f49e26626a728f215b))

## [0.20.0](https://github.com/obris-dev/openmagpie/compare/v0.13.0...v0.20.0) (2026-12-27)


### ⚠ BREAKING CHANGES

* connect-bower's body names the signal `name` (was `label`) and answers `signal_name` (was `signal_label`); the fields routes are /v1/actions/<id>/fields and /v1/watches/<id>/fields (the /inputs paths still answer); `watch action fields --jsonl` carries `source` as `post` or `action`.
* core now needs SECRETS_ENCRYPTION_KEY to start. Saved secrets (a connection's API key, a saved webhook's URL, headers and sign-in) live in a vault, encrypted at rest with this key, so a copy of the database alone doesn't expose them. It's one Fernet key; keep it with your backups, because what it encrypted can't be read without it, and change it only with `make rotate-secrets-key` (`magpie-admin rotate-key` on the self-hosted install). The self-hosted install makes its own when it installs. Moving from 0.13.0 or earlier: run `curl -fsSL https://openmagpie.ai | sh` on the server. It installs the self-hosted version beside your checkout and offers to bring the checkout's data and settings over; the checkout is stopped, not changed. To keep the git checkout instead, run `make upgrade` twice: the first run is 0.13.0's script, which doesn't know the key, so core stops; the second adds it and finishes. Any other deployment sets it in core's environment; make one with `openssl rand -base64 32 | tr '+/' '-_'`.

### ✨ Features

* a feed's watches in the web and CLI, and a delete refusal that links to them ([#211](https://github.com/obris-dev/openmagpie/issues/211)) ([8706698](https://github.com/obris-dev/openmagpie/commit/8706698895f2bf328dfa7c320da4b5afcd8b6140))
* a first-run guide on Activity, and empty lists that say what's missing ([#262](https://github.com/obris-dev/openmagpie/issues/262)) ([69062bf](https://github.com/obris-dev/openmagpie/commit/69062bfd96fb6b97fc4fd75190f61a5cc9db1a60))
* a new feed's first poll can start up to a day back, and resync is one step from the feed's header ([#273](https://github.com/obris-dev/openmagpie/issues/273)) ([c48bdbc](https://github.com/obris-dev/openmagpie/commit/c48bdbc1144dbcbf26e7ff772e32dab8357e40f6))
* a production web image that calls the API on its own origin ([#265](https://github.com/obris-dev/openmagpie/issues/265)) ([04d3e78](https://github.com/obris-dev/openmagpie/commit/04d3e7868e7183a2db404f0f14bb91ac9d8f3add))
* a run's drawer on a step's page, with what the step decided ([#215](https://github.com/obris-dev/openmagpie/issues/215)) ([2686faf](https://github.com/obris-dev/openmagpie/commit/2686faf3ea5e824a4725c79a20cd967d0c5f4b6e))
* a run's drawer shows what it used and what it sent ([#217](https://github.com/obris-dev/openmagpie/issues/217)) ([041ba9a](https://github.com/obris-dev/openmagpie/commit/041ba9ab147da9db0c16451208b93d16b553e99c))
* a run's journey through its watch, in the run drawer ([#216](https://github.com/obris-dev/openmagpie/issues/216)) ([519525d](https://github.com/obris-dev/openmagpie/commit/519525db6324d0200d67f42d71f0529f8e054af2))
* a saved OpenBower signal's Used by, and its delete refused while in use ([#246](https://github.com/obris-dev/openmagpie/issues/246)) ([a98a852](https://github.com/obris-dev/openmagpie/commit/a98a852b2d0fd1f0bfd6b4e4a894147644427c33))
* a self-hosted install: one command, published images, open at the machine's address ([#267](https://github.com/obris-dev/openmagpie/issues/267)) ([b006821](https://github.com/obris-dev/openmagpie/commit/b006821525cae4de0a3c872944e2ebba683b54a7))
* a self-hosted mode that serves any address, with sign-up and cron for an install ([#266](https://github.com/obris-dev/openmagpie/issues/266)) ([cf30d2c](https://github.com/obris-dev/openmagpie/commit/cf30d2c69bf658a42c369d46eb0558b47768690c))
* a time range picker on a watch's pages ([#223](https://github.com/obris-dev/openmagpie/issues/223)) ([1da29ad](https://github.com/obris-dev/openmagpie/commit/1da29addc2d144c4e35423a6dd1a154b01b98f41))
* a watch step's page, with its runs and settings ([#213](https://github.com/obris-dev/openmagpie/issues/213)) ([713422e](https://github.com/obris-dev/openmagpie/commit/713422e17318b56362db2ff28fba29cdcf394ab2))
* a watch's Start, deliveries read Delivered, Send test ([#256](https://github.com/obris-dev/openmagpie/issues/256)) ([75013a6](https://github.com/obris-dev/openmagpie/commit/75013a65aacd0efc4f8f9ca65f26b0da2acfac1e))
* a webhook's auth as Bearer, Basic or an API key ([#232](https://github.com/obris-dev/openmagpie/issues/232)) ([2289369](https://github.com/obris-dev/openmagpie/commit/2289369d3c87b2c9fbf4d12975093492bb377e92))
* add and edit extract steps in the app ([#226](https://github.com/obris-dev/openmagpie/issues/226)) ([55bb53c](https://github.com/obris-dev/openmagpie/commit/55bb53c439fa10688cacb955d873df2a5e6143cd))
* add and edit log steps in the app ([#230](https://github.com/obris-dev/openmagpie/issues/230)) ([1c73f1b](https://github.com/obris-dev/openmagpie/commit/1c73f1ba4b6ed35597184278046977faea2db175))
* add and edit webhook steps in the app ([#231](https://github.com/obris-dev/openmagpie/issues/231)) ([b720151](https://github.com/obris-dev/openmagpie/commit/b7201515a95776ce99eeb18414a3f78b88f62fc6))
* an account-wide Activity read, where posts got to across watches ([#257](https://github.com/obris-dev/openmagpie/issues/257)) ([cfa1424](https://github.com/obris-dev/openmagpie/commit/cfa1424c5977c35bae91a11aa25e916369ba46e0))
* an OpenBower step can send to a saved signal ([#245](https://github.com/obris-dev/openmagpie/issues/245)) ([e0ee712](https://github.com/obris-dev/openmagpie/commit/e0ee7125e975f4400902abdfb921c9aa48fa8595))
* connect-bower saves its signal, and makes one from a step's columns ([#251](https://github.com/obris-dev/openmagpie/issues/251)) ([ed9aacf](https://github.com/obris-dev/openmagpie/commit/ed9aacf9f720d67b28650cda040ec9fb25da1e74))
* connections and a vault for account secrets ([#239](https://github.com/obris-dev/openmagpie/issues/239)) ([c19fc51](https://github.com/obris-dev/openmagpie/commit/c19fc51ca471ee26db115a89ef280ff0db965857))
* **core:** resuming or creating a feed or watch starts from now ([#209](https://github.com/obris-dev/openmagpie/issues/209)) ([6f2646e](https://github.com/obris-dev/openmagpie/commit/6f2646eb7b4689e2b32d869faf13dece8e1a55e6))
* create a watch, add and edit filters, remove steps in the app ([#224](https://github.com/obris-dev/openmagpie/issues/224)) ([7f1cba5](https://github.com/obris-dev/openmagpie/commit/7f1cba59b458e86129e50e3c190e1c4186a6cb3a))
* create an OpenBower signal from Settings and the CLI ([#244](https://github.com/obris-dev/openmagpie/issues/244)) ([4d1ef0e](https://github.com/obris-dev/openmagpie/commit/4d1ef0e14ea6c5c8a624c72d9d8bf91815152fc4))
* each watch step's run counts on the watch page ([#212](https://github.com/obris-dev/openmagpie/issues/212)) ([d6af265](https://github.com/obris-dev/openmagpie/commit/d6af2653f55a6e3bee9002f6d6d423f17ba7ce67))
* edit or remove a step from its own page ([#225](https://github.com/obris-dev/openmagpie/issues/225)) ([220e462](https://github.com/obris-dev/openmagpie/commit/220e462e5e31e8210a156a683dcdc0932949fba6))
* ENGINE_REASONING_EFFORT turns a local thinking model's thinking off ([#272](https://github.com/obris-dev/openmagpie/issues/272)) ([c7687e4](https://github.com/obris-dev/openmagpie/commit/c7687e40c95dcf8df1c2cdf996adb2cf93e2b2a1))
* images for arm64 as well as amd64 ([#270](https://github.com/obris-dev/openmagpie/issues/270)) ([a167c77](https://github.com/obris-dev/openmagpie/commit/a167c77c394ab282b93379adbc4650267763dbad))
* magpie-admin runs the install: status, start and stop, settings, ports, passwords, key changes ([#268](https://github.com/obris-dev/openmagpie/issues/268)) ([69f6795](https://github.com/obris-dev/openmagpie/commit/69f679592ff59a897ecc5bf0e457a82366197907))
* move a watch's step, and a step takes values only from steps above it ([#254](https://github.com/obris-dev/openmagpie/issues/254)) ([3a29d5e](https://github.com/obris-dev/openmagpie/commit/3a29d5e231c70ce4eac225085c456642203c22d9))
* outcome tabs on a step's page, and each count links to its tab ([#214](https://github.com/obris-dev/openmagpie/issues/214)) ([4c3f6da](https://github.com/obris-dev/openmagpie/commit/4c3f6da52df5815ced8fa61d82b8efb5a88bdbfb))
* saved OpenBower signals, imported by webhook URL ([#242](https://github.com/obris-dev/openmagpie/issues/242)) ([d49503a](https://github.com/obris-dev/openmagpie/commit/d49503a5c4a9d84cbf674ed03f28ee7fb00a46b1))
* saved webhooks in Settings, the API and the CLI ([#234](https://github.com/obris-dev/openmagpie/issues/234)) ([3a5281e](https://github.com/obris-dev/openmagpie/commit/3a5281e28ea6e1c739685bc015726b3c1025ec2d))
* send a test from an OpenBower step, and from any saved step in the CLI ([#249](https://github.com/obris-dev/openmagpie/issues/249)) ([f87f30e](https://github.com/obris-dev/openmagpie/commit/f87f30ef9000f5e641b63c85a2802581c1f1efdd))
* Settings | OpenBower, connect OpenBower from the web ([#240](https://github.com/obris-dev/openmagpie/issues/240)) ([73490ba](https://github.com/obris-dev/openmagpie/commit/73490ba17d0c9d3601907c739294dcf19177d2ca))
* start a watch or resume a feed from an earlier time, to pick up the posts it missed ([#274](https://github.com/obris-dev/openmagpie/issues/274)) ([86171bb](https://github.com/obris-dev/openmagpie/commit/86171bbe806a17cc97f55d9917fdd2ea837250d4))
* steps take other steps' outputs, so deliveries send what Extract found ([#228](https://github.com/obris-dev/openmagpie/issues/228)) ([f7bb692](https://github.com/obris-dev/openmagpie/commit/f7bb692034dc842711bdec345f0ada3c18e96429))
* the Activity page, figures, a chart and each watch's share across your watches ([#259](https://github.com/obris-dev/openmagpie/issues/259)) ([0aff5fa](https://github.com/obris-dev/openmagpie/commit/0aff5fa1fbc0c9c400c63f88ea6fe44a1e8484d7))
* **web:** a watch page with its steps and feeds ([#210](https://github.com/obris-dev/openmagpie/issues/210)) ([9e6c9ed](https://github.com/obris-dev/openmagpie/commit/9e6c9ed8c73c09f108734ae4241ab66c77f594e4))
* **web:** a watches list with each watch's feeds and steps ([#208](https://github.com/obris-dev/openmagpie/issues/208)) ([9d789bf](https://github.com/obris-dev/openmagpie/commit/9d789bf001d6393ca141ddde317fb296b0af6618))
* **web:** add and edit an OpenBower step that sends to a saved signal ([#247](https://github.com/obris-dev/openmagpie/issues/247)) ([6b4afb1](https://github.com/obris-dev/openmagpie/commit/6b4afb1620fa05331745a2a66f8a40f9309b4fac))
* **web:** an app shell with self-renewing sessions ([#201](https://github.com/obris-dev/openmagpie/issues/201)) ([03db0dc](https://github.com/obris-dev/openmagpie/commit/03db0dc0648463d9c167a60697709e2cc53a1d5e))
* **web:** create, edit and delete feeds; add, remove and move sources ([#207](https://github.com/obris-dev/openmagpie/issues/207)) ([9220da1](https://github.com/obris-dev/openmagpie/commit/9220da1305dd1662c2874557873c31d3648b8e6d))
* **web:** Feeds screens, a cleaner app look, and time-ordered feed lists ([#206](https://github.com/obris-dev/openmagpie/issues/206)) ([52621a6](https://github.com/obris-dev/openmagpie/commit/52621a6492b647fbc4d32afb70fe2fc40669d02a))
* webhook steps send to saved webhooks ([#235](https://github.com/obris-dev/openmagpie/issues/235)) ([f968e08](https://github.com/obris-dev/openmagpie/commit/f968e0818ff2d845fd5939df99898b522353d9d9))
* **web:** move a watch's steps from their menu, or drag them on desktop ([#255](https://github.com/obris-dev/openmagpie/issues/255)) ([6962329](https://github.com/obris-dev/openmagpie/commit/69623295de2d00108e3a38e600a0c6c2923bf038))
* **web:** New signal in an OpenBower step's Send to, made from the step's columns ([#252](https://github.com/obris-dev/openmagpie/issues/252)) ([f40a108](https://github.com/obris-dev/openmagpie/commit/f40a108988e5dd3edf5063aef7f05091f69f0b00))
* **web:** send a test from an OpenBower step; test results as notifications ([#250](https://github.com/obris-dev/openmagpie/issues/250)) ([f1434ea](https://github.com/obris-dev/openmagpie/commit/f1434ea93043d0673203c02b6575d75ef21bdf5a))


### 🐛 Bug Fixes

* a backfill of a digest step goes out as one batch ([#220](https://github.com/obris-dev/openmagpie/issues/220)) ([21a2a7b](https://github.com/obris-dev/openmagpie/commit/21a2a7b542c15522f6efee61b0feea1670c04ac2))
* a log step's matches count as delivered on Activity ([#281](https://github.com/obris-dev/openmagpie/issues/281)) ([c05951e](https://github.com/obris-dev/openmagpie/commit/c05951e5d37ffddbfeff24895f6fa0b51ba2ca26))
* a paused watch runs nothing ([#222](https://github.com/obris-dev/openmagpie/issues/222)) ([41710fc](https://github.com/obris-dev/openmagpie/commit/41710fcbcdb4e21ca30733ae57ca463078efd750))
* follow-ups from the saved webhooks review ([#235](https://github.com/obris-dev/openmagpie/issues/235)) ([#236](https://github.com/obris-dev/openmagpie/issues/236)) ([b3273fd](https://github.com/obris-dev/openmagpie/commit/b3273fd69038a869b0338618a767e3ab3f3eb001))
* **marketing:** offer a UI notification instead of a hosted version ([#202](https://github.com/obris-dev/openmagpie/issues/202)) ([aeed273](https://github.com/obris-dev/openmagpie/commit/aeed27397be002fe8165f12b3deb817e64b8fe1f))
* refuse a watch dry run, say when a start's earlier posts weren't run, and resume from the row ([#279](https://github.com/obris-dev/openmagpie/issues/279)) ([d6a676a](https://github.com/obris-dev/openmagpie/commit/d6a676afd710b2674aa3ddae9a432819f125d024))
* sign-up and sign-in say what's wrong under the field ([#263](https://github.com/obris-dev/openmagpie/issues/263)) ([ac366b7](https://github.com/obris-dev/openmagpie/commit/ac366b77c423d84b9a14dbc3b91393f566b22bd1))
* **web:** failed reads say so with Retry everywhere; a drawer whose record was deleted closes and says so ([#253](https://github.com/obris-dev/openmagpie/issues/253)) ([fbb7c1d](https://github.com/obris-dev/openmagpie/commit/fbb7c1dd7da7cc7f516839657538aae4b861e0c7))

## [0.13.0](https://github.com/obris-dev/openmagpie/compare/v0.12.2...v0.13.0) (2026-11-20)


### ✨ Features

* **sources:** a Product Hunt launches connector ([#197](https://github.com/obris-dev/openmagpie/issues/197)) ([5fa236e](https://github.com/obris-dev/openmagpie/commit/5fa236eab7a6cacf7497a1e1d16b78abefcd4f5f))


### 🐛 Bug Fixes

* **core:** Reddit User-Agent reports the OS the server runs on ([#198](https://github.com/obris-dev/openmagpie/issues/198)) ([486d56e](https://github.com/obris-dev/openmagpie/commit/486d56e2704225e466813b04fd2a1d1c3e0fb293))

## [0.12.2](https://github.com/obris-dev/openmagpie/compare/v0.12.1...v0.12.2) (2026-11-19)


### 🐛 Bug Fixes

* **core:** let self-hosts add ALLOWED_HOSTS from .env in local settings ([#195](https://github.com/obris-dev/openmagpie/issues/195)) ([ea4c50d](https://github.com/obris-dev/openmagpie/commit/ea4c50dd94abfe7b90a789b15787df282ac58b5f))

## [0.12.1](https://github.com/obris-dev/openmagpie/compare/v0.12.0...v0.12.1) (2026-11-19)


### 🐛 Bug Fixes

* **core:** send a descriptive User-Agent to Reddit RSS ([#193](https://github.com/obris-dev/openmagpie/issues/193)) ([62829ae](https://github.com/obris-dev/openmagpie/commit/62829ae70a0e0bf3b769b36e7cc9a6f5c99ef39e))

## [0.12.0](https://github.com/obris-dev/openmagpie/compare/v0.11.0...v0.12.0) (2026-11-17)


### ✨ Features

* **watches:** a bower action, and connect-bower to provision it ([#189](https://github.com/obris-dev/openmagpie/issues/189)) ([bc8da5a](https://github.com/obris-dev/openmagpie/commit/bc8da5ace3f23d8bce51a5068eaa8012e189f65c))

## [0.11.0](https://github.com/obris-dev/openmagpie/compare/v0.10.0...v0.11.0) (2026-10-13)


### ⚠ BREAKING CHANGES

* **jobs:** `JOB_LOCK_TIMEOUT_SECONDS` is replaced by `JOB_LOCK_LEASE_SECONDS` (default 300) and `JOB_LOCK_MAX_HOLD_SECONDS` (default 86400); leaving the old variable set now fails startup with a message naming the new ones. Upgrading from v0.10.0 or earlier: the running `make upgrade` is the OLD script (the shell keeps reading the file it already opened), which recreates the core container under any in-flight job pass, and a pass killed that way holds its lock for a day under the old code. If you run `make up-jobs`, run `make down-jobs` before upgrading and `make up-jobs` after. If `make up-jobs` afterwards reports a lock HELD with nothing running, clear it once: `make local-manage CMD="clear_job_locks --all"`.

### 🐛 Bug Fixes

* **jobs:** job locks are renewed leases that lapse when a pass dies; upgrade stops passes before the rebuild ([#185](https://github.com/obris-dev/openmagpie/issues/185)) ([d6c1b97](https://github.com/obris-dev/openmagpie/commit/d6c1b97f97331bbcb9afd854d1b10028e85f9073))

## [0.10.0](https://github.com/obris-dev/openmagpie/compare/v0.9.0...v0.10.0) (2026-10-13)


### ✨ Features

* **cli:** seek a source's or feed's polling watermark ([#182](https://github.com/obris-dev/openmagpie/issues/182)) ([9038a01](https://github.com/obris-dev/openmagpie/commit/9038a019a67ddc1069ffb5a3c7d1dfded029edd1))

## [0.9.0](https://github.com/obris-dev/openmagpie/compare/v0.8.0...v0.9.0) (2026-09-01)


### ✨ Features

* **sources:** add YouTube search connector (yt-dlp) ([#177](https://github.com/obris-dev/openmagpie/issues/177)) ([eba9c80](https://github.com/obris-dev/openmagpie/commit/eba9c8046a4076c04469e4d5951415d51852a578))
* **sources:** X/Twitter social listening (twikit connector) + README update ([#175](https://github.com/obris-dev/openmagpie/issues/175)) ([8eb500a](https://github.com/obris-dev/openmagpie/commit/8eb500a2cf660153fb348fd28809ebad84034496))


### 🐛 Bug Fixes

* **sources:** twitter/youtube connector follow-ups (session config, rate limits, docs) ([#180](https://github.com/obris-dev/openmagpie/issues/180)) ([c08bcae](https://github.com/obris-dev/openmagpie/commit/c08bcae4c985fbcd57607ac838ffac0e406917e0))

## [0.8.0](https://github.com/obris-dev/openmagpie/compare/v0.7.0...v0.8.0) (2026-07-23)


### ✨ Features

* **core:** linked-article enrichment via challenge-bypass sidecar, per-kind fetch target ([#171](https://github.com/obris-dev/openmagpie/issues/171)) ([cd31f8f](https://github.com/obris-dev/openmagpie/commit/cd31f8f3cd5dbf369ab01a43115f9ce88eafe1ce))
  * **Filters read the full article, not the teaser**: `semantic_filter` judging and `extract` now score against the whole article body, recovered even from Cloudflare-style challenge walls via the bypass sidecar, so relevance and extracted fields are far more accurate on link-out sources (HN, RSS).
* **core:** make watch-action + source kinds plugin-extensible ([#170](https://github.com/obris-dev/openmagpie/issues/170)) ([c4cb1b2](https://github.com/obris-dev/openmagpie/commit/c4cb1b2cd50f582d24e7bacce9d0e9bf9e06c253))
  * **Custom kinds without forking core**: a fork or downstream can add its own typed watch-action and source/connector kinds with zero `apps/core` edits, so custom kinds stay type-checked end to end and the fork stays cleanly mergeable with upstream.
* **core:** plugins app, a registration + routing layer for forks & third-party plugins ([#169](https://github.com/obris-dev/openmagpie/issues/169)) ([ec76be4](https://github.com/obris-dev/openmagpie/commit/ec76be49655163fa7573fa5d1d4a629072366003))
  * **Installable, self-registering plugins**: enable third-party or fork plugins that register themselves via an import path or a pip entry point, with no core registry edits, and a broken plugin is logged and skipped rather than taking the app down.
* **links:** URL shortener with deduplicated click analytics ([#173](https://github.com/obris-dev/openmagpie/issues/173)) ([3212e0e](https://github.com/obris-dev/openmagpie/commit/3212e0e4b79590d266c95ba96dfc9b9b8bafa0f1))
  * **Short links on your own domain**: mint a compact `host/code` link to any destination (an auto-generated code, or a custom vanity slug) and hand it out anywhere a long URL is awkward.
  * **Deduplicated click analytics**: each link tracks unique visitors, with refreshes and bots collapsed so they don't inflate the count, plus a per-country breakdown, without ever storing a raw visitor IP.
  * **List and revoke**: review every link with its click stats, and delete one to take it offline when you're done with it.
* version visibility + self-upgrade paths ([#165](https://github.com/obris-dev/openmagpie/issues/165)) ([6d7786f](https://github.com/obris-dev/openmagpie/commit/6d7786ff999bf264437a31da7a59fdf74cac2fc0))
  * **Stay current in place**: `make upgrade` advances a self-hosted stack to the latest release and migrates with your data preserved, the server reports its version on `/healthz`, and `magpie version` flags when your CLI or server is behind its track (`magpie upgrade` self-updates the CLI).
* **watches:** concurrent drain + engine rate-limit backoff + graceful job shutdown ([#172](https://github.com/obris-dev/openmagpie/issues/172)) ([ac421c6](https://github.com/obris-dev/openmagpie/commit/ac421c62d60f15790bcf49fab510e536e4f74785))
  * **Backfills that finish in hours, not days**: run drains process concurrently (bounded by `WATCH_RUN_DRAIN_CONCURRENCY`), with engine rate-limit backoff so a 429 burst waits instead of failing the whole queue, and graceful job shutdown that releases locks cleanly instead of piling up passes.

## [0.7.0](https://github.com/obris-dev/openmagpie/compare/v0.6.0...v0.7.0) (2026-07-08)


### ✨ Features

* backfill — re-run a watch action over the previous step's passes ([#163](https://github.com/obris-dev/openmagpie/issues/163)) ([5485192](https://github.com/obris-dev/openmagpie/commit/548519294605d5f453ac97cd0dcff2faeee6e36c))
  * **Reprocess an action over history**: `magpie backfill` queues a re-run of one action over the items its previous step already passed (or, for a chain-head action, the watch's own feed items) within a time window — so a config change (e.g. a new `extract` field set) can be applied to past items without replaying the whole pipeline. Runs as a queued background job (the API returns immediately); `--dry-run` shows the size first.
  * **Additive or full replace**: additive by default (fills only items the action never processed, non-destructive); `--replace` regenerates that action's output AND every downstream action's, from the action down. A time window is required (occurred-time and/or the source run's completion), so a backfill is always explicitly scoped.
* **web:** blog at /blog, shared cross-origin theme, bundled brand assets ([#157](https://github.com/obris-dev/openmagpie/issues/157)) ([e10a3c4](https://github.com/obris-dev/openmagpie/commit/e10a3c4d7bc3afb0583429ef2350cfa2761eb8fe))

## [0.6.0](https://github.com/obris-dev/openmagpie/compare/v0.5.0...v0.6.0) (2026-07-01)


### Features

* **auth:** AuthUser as a shared contract across server, CLI, and web ([#154](https://github.com/obris-dev/openmagpie/issues/154)) ([beeaa99](https://github.com/obris-dev/openmagpie/commit/beeaa993f6e97071931376719e012219d7525c23))
  * **Typed API contract across every surface**: the user identity (`AuthUser`) and the per-kind blobs on the wire (a `WatchAction`'s `config`, a `Feed`'s `data`, a `WatchActionRun`'s `result`) are now typed discriminated unions keyed by `kind`, so a client narrows a payload to its exact shape (a `semantic_filter` action's config vs a `webhook`'s) rather than reading an opaque object. The web client migrated to zod 4 and generates its validators from this contract.
  * **Every user belongs to an account**: `AuthUser.account_id` is non-null across the `/v1/auth` responses, and `createsuperuser` now requires an `account_id` (binding the admin to that account). A stored `config` or `result` that no longer validates degrades to `null` on the wire instead of failing the read.
* **schema:** generate + guard the cross-boundary JSON Schema ([#151](https://github.com/obris-dev/openmagpie/issues/151)) ([4b57414](https://github.com/obris-dev/openmagpie/commit/4b5741492b18aae2de0aa4ee3d9f1f7090da0c25))
  * **One contract, no drift**: the API's request / response / config shapes are generated from the Pydantic models into a single committed JSON Schema, and both hops (models to schema, schema to the web's zod validators) are guarded in CI, so the server, CLI, and web all validate against one source instead of hand-mirrored copies. Groundwork for the web client, with no user-facing behavior change on its own.

## [0.5.0](https://github.com/obris-dev/openmagpie/compare/v0.4.1...v0.5.0) (2026-06-30)


### Features

* pause and resume feeds and watches ([#147](https://github.com/obris-dev/openmagpie/issues/147)) ([39f8f85](https://github.com/obris-dev/openmagpie/commit/39f8f85af8a612f84f3c137c66fa0bbcff123144))
  * **Pause and resume feeds and watches**: a feed or watch can now be paused and later resumed, rather than deleted and rebuilt, when you want to stop it for a while. A paused feed stops polling its sources for new items; a paused watch stops running its action chain on incoming items. Resuming picks the work back up. The toggle is a lightweight `PATCH /v1/feeds/<id>` or `PATCH /v1/watches/<id>` with `{"is_active": false}` to pause and `true` to resume, and it flips only the active flag, so a watch's action chain and a feed's source list are left untouched (unlike a full edit, which replaces them). A feed can also be created already paused.

## [0.4.1](https://github.com/obris-dev/openmagpie/compare/v0.4.0...v0.4.1) (2026-06-30)


### Bug Fixes

* **telemetry:** make anonymous telemetry opt-out (Next.js-style) ([#144](https://github.com/obris-dev/openmagpie/issues/144)) ([e8c1f68](https://github.com/obris-dev/openmagpie/commit/e8c1f6858a6f359fbe0f26e5c84332eb478518db))
  * Anonymous usage telemetry is now **on by default** (opt-out), rather than only after an explicit opt-in. It stays anonymous (a random per-install id, never your account or content) and is easy to turn off: `telemetry disable`, `DO_NOT_TRACK=1`, or an empty `POSTHOG_API_KEY`.
  * **Upgrading:** an existing install left on the default starts emitting after this upgrade with no action on your part; opt out with any of the above. Full details in `apps/core/TELEMETRY.md`.

## [0.4.0](https://github.com/obris-dev/openmagpie/compare/v0.3.4...v0.4.0) (2026-06-29)


### Features

* extract action (hydrate runs) + magpie activity export ([#137](https://github.com/obris-dev/openmagpie/issues/137)) ([e1d7e08](https://github.com/obris-dev/openmagpie/commit/e1d7e08430783224d70fefd3be5c016834980459))
  * **`extract` action kind**: a watch action that uses the LLM to pull a set of fields you declare (each a `name` + a plain-language `description`) out of every item the watch matches, and records them on the item's run. It turns fuzzy incoming content (a headline, a post) into structured data you can report on. It only enriches (it never drops items), so it runs after a relevance filter rather than in place of one.
  * **Activity time windows**: you can now scope a watch's activity to a time range, by when an item was published (`occurred`) or when its run finished (`completed`), given as either a duration like `7d` or an exact date. Lets a view or export cover, say, just the last 30 days.

## [0.3.4](https://github.com/obris-dev/openmagpie/compare/v0.3.3...v0.3.4) (2026-06-24)


### Bug Fixes

* **watches:** the single-action endpoints (`POST /v1/watches/<id>/actions`, `PUT /v1/actions/<id>`) now accept `?dry_run=true` - validate and return the would-be action without persisting (mirroring the whole-watch create/edit dry-run), so a client can preview a single-action add or edit before applying. ([#133](https://github.com/obris-dev/openmagpie/issues/133)) ([0d4cd29](https://github.com/obris-dev/openmagpie/commit/0d4cd29b84648dbb7a5d97327ebb1e90241502f1))

## [0.3.3](https://github.com/obris-dev/openmagpie/compare/v0.3.2...v0.3.3) (2026-06-24)


### Changed

* **schema/core:** `spec_hash` now derives from a shared `canonical_spec` source-identity used by both the server and the magpie CLI — an internal refactor with byte-identical hashes and no behavior change (shipped alongside the CLI's `feed edit` sources-diff warning). ([#130](https://github.com/obris-dev/openmagpie/issues/130)) ([d02ace9](https://github.com/obris-dev/openmagpie/commit/d02ace997b10e4f3d5f05785956c4570c4f36a6c))

## [0.3.2](https://github.com/obris-dev/openmagpie/compare/v0.3.1...v0.3.2) (2026-06-23)


### Bug Fixes

* **sources:** when a Reddit poll is rate-limited (429), wait exactly as long as Reddit's `x-ratelimit-reset` header asks instead of guessing exponential backoff — so the retry lands right when the ~40s window reopens rather than hammering it while it's still closed. ([#128](https://github.com/obris-dev/openmagpie/issues/128)) ([60d54cb](https://github.com/obris-dev/openmagpie/commit/60d54cb759bc8dab4b1123980868c5a4841d0b92))

## [0.3.1](https://github.com/obris-dev/openmagpie/compare/v0.3.0...v0.3.1) (2026-06-23)


### Performance Improvements

* **reddit:** poll all of a feed's subreddit sources in one combined `/r/a+b+c/new.rss` request instead of one per sub — cuts Reddit calls per poll cycle from N to ~1, ending the per-IP rate-limit (429) storms a many-subreddit feed used to hit. Each source keeps its own watermark, and case-only-variant subreddits (`r/Python` ≡ `r/python`) collapse to a single source. ([#126](https://github.com/obris-dev/openmagpie/issues/126)) ([5c8e811](https://github.com/obris-dev/openmagpie/commit/5c8e811d6f87022afe840918154c566fb75f00bf))

## [0.3.0](https://github.com/obris-dev/openmagpie/compare/v0.2.0...v0.3.0) (2026-06-23)


### Features

* **telemetry:** anonymous, opt-in product telemetry — off by default, owner-consented, never sends your content; PostHog Cloud (US); milestone events + a daily rolled-up heartbeat ([#123](https://github.com/obris-dev/openmagpie/issues/123)) ([8b08f66](https://github.com/obris-dev/openmagpie/commit/8b08f66e46737b8fabe5c5ce676dbcbe5991a6f5))

## [0.2.0](https://github.com/obris-dev/openmagpie/compare/v0.1.0...v0.2.0) (2026-06-21)


### Features

* **Hacker News connectors** (`hn_feed`, `hn_comment`): listen to HN story feeds (new / Show HN / Ask HN) and a keyword-filtered slice of the comment stream via the Algolia API. ([#112](https://github.com/obris-dev/openmagpie/issues/112))
* **Linked-article enrichment:** the semantic filter now fetches a post's linked article and scores relevance on its content, not just the title (opt out with `fetch_external_content: false`); outbound fetches are SSRF-contained behind a pinned-IP transport. ([#112](https://github.com/obris-dev/openmagpie/issues/112))

## 0.1.0 (2026-06-16)


### Features

* **auth:** personal access tokens for headless CLI login ([#85](https://github.com/obris-dev/openmagpie/issues/85)) ([cdc349f](https://github.com/obris-dev/openmagpie/commit/cdc349f74dd1f86e7e35ffbf8284c8205aa93f95))
* **auth:** web auth UI + magpie CLI + device-flow handshake ([762f366](https://github.com/obris-dev/openmagpie/commit/762f36601c7d55eedd67962d87816f5e759925c9))
* **auth:** web auth UI + magpie CLI + device-flow handshake ([c482818](https://github.com/obris-dev/openmagpie/commit/c4828187319f2c08cca484dfbda0843310612f02))
* CLI information-architecture migration (integration branch) ([#76](https://github.com/obris-dev/openmagpie/issues/76)) ([adb2b87](https://github.com/obris-dev/openmagpie/commit/adb2b8717a7f19cea96437323436c07bd9e42956))
* **cli:** magpie listener create + list + template ([16b531b](https://github.com/obris-dev/openmagpie/commit/16b531b7e18fd1f9be6be791c619841a1332c416))
* **cli:** magpie quickstart wizard + /v1/engines status endpoint ([064685f](https://github.com/obris-dev/openmagpie/commit/064685f657a81ea2bf34fe75a1e4dfb55fe2661c))
* **cli:** magpie quickstart wizard + /v1/engines status endpoint ([413e7db](https://github.com/obris-dev/openmagpie/commit/413e7db3c86893597107050a296d35536f7c5603))
* **cli:** vendor openmagpie-schema into the wheel for standalone install ([76b3be5](https://github.com/obris-dev/openmagpie/commit/76b3be5301dcdfc6a788511ff06e66d2601de718))
* **cli:** vendor openmagpie-schema into the wheel for standalone install ([82e85e4](https://github.com/obris-dev/openmagpie/commit/82e85e43f05a66ae6496bcf989d813c88bf63804))
* **cli:** watch action deliveries view ([de423d6](https://github.com/obris-dev/openmagpie/commit/de423d6542a92d36d0a2607c87ba2e76411dfda0))
* **engine:** generalize relevance engine to any OpenAI-compatible LLM ([#84](https://github.com/obris-dev/openmagpie/issues/84)) ([05767d9](https://github.com/obris-dev/openmagpie/commit/05767d9d86bdff752e9e74c748e6a585db9a4ec5))
* **engine:** per-kind how-to hint on EngineStatus ([edaa6a8](https://github.com/obris-dev/openmagpie/commit/edaa6a8c3f51b316ad3855a4615efb5b3e1450d4))
* **engine:** per-listener model override + engine-owned validation ([cccc7f4](https://github.com/obris-dev/openmagpie/commit/cccc7f451de2a013e835ae41b37b4696d9bbe888))
* **engine:** per-listener model override + Ollama availability check ([53d9ed1](https://github.com/obris-dev/openmagpie/commit/53d9ed1df9125400feaab94298f6e66a487b7c7f))
* **feeds + listeners:** create-time watermark, backfill UX, judge ETA ([4e492f0](https://github.com/obris-dev/openmagpie/commit/4e492f0879b4c9fcf65bf67705e9009fffd3fc3a))
* **feeds + listeners:** create-time watermark, backfill UX, judge ETA ([dffcdb7](https://github.com/obris-dev/openmagpie/commit/dffcdb72284ca1e53474f0317d4beebcaec3ba55))
* **feeds:** Feed primitive + Listener subscription model (v1, no backward compat) ([1964637](https://github.com/obris-dev/openmagpie/commit/19646376862ece229aeb266f2271cfe9e3c45bec))
* **feeds:** Feed primitive + Listener subscription model (v1, no backward compat) ([180b72a](https://github.com/obris-dev/openmagpie/commit/180b72af142deab58f97dc267ed219fc7534beb1))
* **feeds:** renewable poll lock lease so any feed size polls reliably ([6d828f2](https://github.com/obris-dev/openmagpie/commit/6d828f2d502f4401cba1e9a3b97e0b735b9e70f0))
* **feeds:** renewable poll-lock lease so any feed size polls reliably ([71656a7](https://github.com/obris-dev/openmagpie/commit/71656a797b97b422f8b581cb9dd4b9b2658a55fb))
* **feeds:** Source rows + magpie feed source verbs ([722379f](https://github.com/obris-dev/openmagpie/commit/722379fb23f7e724a5c55588135423e428bb0cdf))
* **judgment:** bounded retry on transient judge failures ([bfd1a8a](https://github.com/obris-dev/openmagpie/commit/bfd1a8ae30a4d248f1ce79e167d8054c4a39ef1a))
* **judgment:** bounded retry on transient judge failures ([3399e97](https://github.com/obris-dev/openmagpie/commit/3399e976cf4efd0a0ce5bd079b3c45eeb6e801d7))
* **listener:** relevance_score, rewind, payload-sample ([eee5883](https://github.com/obris-dev/openmagpie/commit/eee5883d315fb43da2aabbd03648139362f8cabd))
* **listener:** relevance_score, rewind, payload-sample (+ scoping mixins, preview service) ([48cdfd8](https://github.com/obris-dev/openmagpie/commit/48cdfd8f4119cbd2894ba046f2923f5e39fdabf4))
* **listeners:** dry-run validate + confirm before create ([9de07c3](https://github.com/obris-dev/openmagpie/commit/9de07c34a548d9936e83ddb080ec44bb021aa3d0))
* **listeners:** HTTP API for creating + listing listeners ([206c103](https://github.com/obris-dev/openmagpie/commit/206c103d83fe51788f7dd8576204236fe493f0b1))
* **listeners:** HTTP API for creating + listing listeners ([96c96b5](https://github.com/obris-dev/openmagpie/commit/96c96b5e9d5c89f1c76160b4f77198ff84c13cf5))
* **listeners:** log cold-start watermark init ([bbcd663](https://github.com/obris-dev/openmagpie/commit/bbcd663c348ad37ee40297cd51bc4265a904877d))
* **listeners:** magpie listener hits — paginated review + JSON / CSV ([774ca7d](https://github.com/obris-dev/openmagpie/commit/774ca7d8aa679288a3e87c7b824e4a3d9c7fbb51))
* **listeners:** persist judge cursor incrementally ([cab62a7](https://github.com/obris-dev/openmagpie/commit/cab62a79a2c0b9bb46a3e9fee1e84ff8f5eec70a))
* **listeners:** persist judge cursor incrementally, not just at end ([a349484](https://github.com/obris-dev/openmagpie/commit/a34948462458355ba690e5fefa072bd3d1da9434))
* **listeners:** single-listener get / edit / delete (CRUD) ([cc71fd4](https://github.com/obris-dev/openmagpie/commit/cc71fd488bc6c159f77be5706102001223438110))
* **listeners:** single-listener get / edit / delete (CRUD) ([be05108](https://github.com/obris-dev/openmagpie/commit/be05108350cd01b9428ed8cb9a46435e9d88ce96))
* **marketing:** serve the curl|sh quickstart installer ([#74](https://github.com/obris-dev/openmagpie/issues/74)) ([dfee118](https://github.com/obris-dev/openmagpie/commit/dfee1180b5f69c96a8a9737a053dfed07776ab9f))
* move to Postgres (multi-writer pipeline needs MVCC) ([f4c7775](https://github.com/obris-dev/openmagpie/commit/f4c7775b785a1b1f6223599103f14abfbd557e77))
* move to Postgres (multi-writer pipeline needs MVCC) ([2d25380](https://github.com/obris-dev/openmagpie/commit/2d253808c5a97f753fc9fea7ef6869e6db078114))
* one-command quickstart seed (make quickstart -&gt; a real match) ([#69](https://github.com/obris-dev/openmagpie/issues/69)) ([00cac92](https://github.com/obris-dev/openmagpie/commit/00cac92979eb59879973c61b34f7d9bf49f09e04))
* openmagpie v0 — event-sourced semantic listener ([fc1db1b](https://github.com/obris-dev/openmagpie/commit/fc1db1b0b529cd758662f69a9dedda0195e29a5c))
* openmagpie v0 — event-sourced semantic listener (engine layer) ([a098179](https://github.com/obris-dev/openmagpie/commit/a09817986610b9321c4eb42159bcc2f7b642c514))
* production-deployable images (gunicorn + email-render Dockerfile + GHCR CI) ([#58](https://github.com/obris-dev/openmagpie/issues/58)) ([3e2b815](https://github.com/obris-dev/openmagpie/commit/3e2b81525e9f98bb28706d292d7e5b368f3a56b8))
* **quickstart:** diagnose LLM probe failures + harden uv preflight ([#92](https://github.com/obris-dev/openmagpie/issues/92)) ([ef600a0](https://github.com/obris-dev/openmagpie/commit/ef600a0bcc51941c2dc7347f53414f28ca6e795a))
* **quickstart:** personalized, editable quickstart seed ([#94](https://github.com/obris-dev/openmagpie/issues/94)) ([4695aca](https://github.com/obris-dev/openmagpie/commit/4695aca4330ca0df46154aee5c93445556b95ec7))
* **quickstart:** pin curl|sh install to the latest release tag ([#100](https://github.com/obris-dev/openmagpie/issues/100)) ([ed13302](https://github.com/obris-dev/openmagpie/commit/ed133026405ddc00c04ca18ac3dbe826ed19dbf2))
* **rss:** challenge-bypass sidecar fallback + connector hardening ([e2bec0c](https://github.com/obris-dev/openmagpie/commit/e2bec0c4d9460ebe64b17ae71fd6dd1de5cec79e))
* **rss:** FlareSolverr sidecar for Cloudflare-challenge fallback ([7740263](https://github.com/obris-dev/openmagpie/commit/7740263a9cf31a60d63e348dc3a87743349531f2))
* **schema:** webhook payload contract, HTTP method, delivery wire ([6146d7e](https://github.com/obris-dev/openmagpie/commit/6146d7ecefeb6ad66b41824b113cf03fdddac82d))
* **scripts:** make-free quickstart installer + friendly Docker preflight ([#73](https://github.com/obris-dev/openmagpie/issues/73)) ([9a60544](https://github.com/obris-dev/openmagpie/commit/9a6054417b624ce42b1071f5194d23b55fbe6c77))
* **settings:** cloud settings module + cloud/local env naming ([#57](https://github.com/obris-dev/openmagpie/issues/57)) ([e3b796a](https://github.com/obris-dev/openmagpie/commit/e3b796a802aa7f5679ae5b70465bba12f1803048))
* **sources:** flatten CuratedFeedConfig.streams into a Source table ([f028618](https://github.com/obris-dev/openmagpie/commit/f028618e9b4608435a99516d02eac91bfb1e5b27))
* **sources:** generic RSS / Atom connector ([463f429](https://github.com/obris-dev/openmagpie/commit/463f42971bff87fa34bc2481b7e84ed83decb540))
* **sources:** generic RSS / Atom connector behind `kind: rss` ([b6130a6](https://github.com/obris-dev/openmagpie/commit/b6130a656b99a146062864302d11ed64dceb73d7))
* **sources:** log when a rate-limited page succeeds after retrying ([#93](https://github.com/obris-dev/openmagpie/issues/93)) ([d982b90](https://github.com/obris-dev/openmagpie/commit/d982b903607b3c2efddd38769236afcc0f30aecf))
* transactional email queue + render sidecar (waitlist welcome) ([#56](https://github.com/obris-dev/openmagpie/issues/56)) ([f9b9f80](https://github.com/obris-dev/openmagpie/commit/f9b9f80c0febdfaa3153733bb7bc4ae5e0d531d5))
* **v2:** delivery actions (webhook + log) + stable action ids ([caa0144](https://github.com/obris-dev/openmagpie/commit/caa0144c94e120e7c4ac666d282273eb6428ab07))
* **v2:** digest delivery — fixed-window batched webhook/log ([b6bb208](https://github.com/obris-dev/openmagpie/commit/b6bb2084a64434220d086d1ac1bc1e29e76fc016))
* **v2:** relocate SourcePayload, drop Listener / Event / notifier code ([37a07cd](https://github.com/obris-dev/openmagpie/commit/37a07cd15e0d60872efb94d2f99814a572ff675c))
* **v2:** relocate SourcePayload, drop Listener / Event / notifier code ([72ebfb7](https://github.com/obris-dev/openmagpie/commit/72ebfb71c1cf3b1d7953c3ad7c4cc77d9a953442))
* **v2:** Watch / WatchPath / WatchAction / WatchActionRun / WatchFeed models ([37eaece](https://github.com/obris-dev/openmagpie/commit/37eaece736b74868c931e8c3f373f1aa5cdb23d0))
* **v2:** Watch + WatchPath + WatchAction + WatchActionRun + WatchFeed models ([66e1cc9](https://github.com/obris-dev/openmagpie/commit/66e1cc9614bfd8c5204e0a4b9000a9d092a84183))
* **v2:** watch action activity — run audit-log endpoint + CLI ([5e73222](https://github.com/obris-dev/openmagpie/commit/5e73222abdeb0976e972ca5256519e0969f4bab3))
* **v2:** watch action activity — run audit-log endpoint + CLI ([8d9cc2e](https://github.com/obris-dev/openmagpie/commit/8d9cc2e338b0bb56ce69ee248ac53efb748ebee1))
* **v2:** Watch CRUD vertical slice — schema + server API + magpie watch CLI ([d03914e](https://github.com/obris-dev/openmagpie/commit/d03914e091a0de33957b7a42d0af721f730bf4d8))
* **v2:** Watch CRUD vertical slice — schema + server API + magpie watch CLI ([8e91a18](https://github.com/obris-dev/openmagpie/commit/8e91a18fa7af0df76907f0f72227f87b766f1c30))
* **v2:** watches actually run — action execution + trigger/drain crons ([91f6f65](https://github.com/obris-dev/openmagpie/commit/91f6f65e2b9d554cc67002082dc9022b633558de))
* **v2:** watches actually run — action execution + trigger/drain crons ([b1c480b](https://github.com/obris-dev/openmagpie/commit/b1c480b94cf28cf3adc60e45b7771fd19f85cb7a))
* **v2:** watches digest delivery ([763a3c4](https://github.com/obris-dev/openmagpie/commit/763a3c4e0de2913d46608566ba97a0e171756406))
* **v2:** WebhookAction + LogAction (delivery actions) ([c0c8005](https://github.com/obris-dev/openmagpie/commit/c0c80057dd3132c3de4a26c02ce4efcc9dcf9df0))
* waitlist signup (backend + marketing form + shared toast) ([#55](https://github.com/obris-dev/openmagpie/issues/55)) ([a0591f3](https://github.com/obris-dev/openmagpie/commit/a0591f35713357e4439a961a8512e3cfd40d9118))
* **waitlist:** capture which offering a signup is waiting for ([#63](https://github.com/obris-dev/openmagpie/issues/63)) ([a6bb0dd](https://github.com/obris-dev/openmagpie/commit/a6bb0dd771595faeb04887a32ada0d00756a4eed))
* **waitlist:** most-wanted-source vote (multi-select) on the confirm card ([#65](https://github.com/obris-dev/openmagpie/issues/65)) ([f414994](https://github.com/obris-dev/openmagpie/commit/f4149947c9c957e135bfdb14e7f277290e430ad3))
* **watches:** activity summary by window (evaluation-time) + richer run rows ([bf5f12f](https://github.com/obris-dev/openmagpie/commit/bf5f12f917c2a23fcef42e39be2aad10c9db30c5))
* **watches:** address actions by id alone (leaf-only CLI + flat routes) ([b4274ab](https://github.com/obris-dev/openmagpie/commit/b4274abd6f682294051db097dc51a74c01c8c216))
* **watches:** drain emits periodic per-action progress logs ([36ae0fb](https://github.com/obris-dev/openmagpie/commit/36ae0fb244ad009cb0e70953703dfa3a90943d72))
* **watches:** drain emits periodic per-action progress logs ([9f51ea7](https://github.com/obris-dev/openmagpie/commit/9f51ea7c62b233cd4622141904b514e7af14cfdc))
* **watches:** lead drain line with progress, add action id ([7e5e946](https://github.com/obris-dev/openmagpie/commit/7e5e94659f57492a6afd4d0914be19d1e35649ca))
* **watches:** leaf-only action CLI + windowed activity summary ([ca7fa6a](https://github.com/obris-dev/openmagpie/commit/ca7fa6aac84e4715aa641fb2478f6981b58b6bd3))
* **watches:** per-run progress + ETA on the drain pass ([3a03b87](https://github.com/obris-dev/openmagpie/commit/3a03b87a88e07578bd20e23ad9d5b2fc8a1cd894))
* **watches:** record + dedup webhook deliveries ([151bb5c](https://github.com/obris-dev/openmagpie/commit/151bb5c7018801b4c1c082b42a9186d2a12c8ee2))
* **watches:** unified enriched webhook payload + PUT/PATCH ([5056138](https://github.com/obris-dev/openmagpie/commit/50561384d7eff24f0d99b791fab0d416070ad95a))
* **watches:** WatchActionDelivery model + run.delivery_id ([4138dc1](https://github.com/obris-dev/openmagpie/commit/4138dc18b4abb2bd73bf54bad106771235cd0042))
* **web:** Cloudflare Workers deploy for app + marketing (OpenNext) ([#60](https://github.com/obris-dev/openmagpie/issues/60)) ([3e479be](https://github.com/obris-dev/openmagpie/commit/3e479bebd7ec88eb8f3eaf123a6c9e8931523f9a))
* **web:** marketing landing site (apps/marketing) ([#54](https://github.com/obris-dev/openmagpie/issues/54)) ([9d3f100](https://github.com/obris-dev/openmagpie/commit/9d3f10099a5008aa46e13c91066e1a6712c3ed91))


### Bug Fixes

* **cli:** clear the 2 ty diagnostics ([8cbdeac](https://github.com/obris-dev/openmagpie/commit/8cbdeacfdec69788cc0abb4424ac1b1344e7a413))
* **cli:** fail fast on unmodified template across all input modes ([82fa11c](https://github.com/obris-dev/openmagpie/commit/82fa11ce49993c3bc079065da9027458915c8d81))
* **cli:** fail fast on unmodified template across all input modes ([375795b](https://github.com/obris-dev/openmagpie/commit/375795b601f7bb46c187ad17a639a37b0ad1ce24))
* **cli:** render last_polled_at via isoformat; note policy duck-typing ([77bc4a0](https://github.com/obris-dev/openmagpie/commit/77bc4a0af6ab64e9f48f52c9819705f55f0eec5f))
* **cli:** surface a possibly-created id on unexpected responses ([d824015](https://github.com/obris-dev/openmagpie/commit/d824015688d16876b27cec75fc448f6ab0e309b0))
* **cli:** treat missing id as failed persistence, not a '?' success ([4a6650b](https://github.com/obris-dev/openmagpie/commit/4a6650b429b5ecd6d81cb32bfb7173a2e014c544))
* **common:** release job locks on SIGTERM + add clear_job_locks ([#72](https://github.com/obris-dev/openmagpie/issues/72)) ([ac5fc56](https://github.com/obris-dev/openmagpie/commit/ac5fc56024e7b5704f05b6a19299c4dc4e1983d1))
* **core:** own the venv as the non-root user so dev sync works ([#59](https://github.com/obris-dev/openmagpie/issues/59)) ([0400a1c](https://github.com/obris-dev/openmagpie/commit/0400a1ce44afbb11a999467bb6e5274b3048c817))
* **feeds:** add missing migration for FeedItem.data help_text ([61663ca](https://github.com/obris-dev/openmagpie/commit/61663ca366068cb8270f14d08bb32e4693495a69))
* **feeds:** address post-merge review of the quickstart seed ([#69](https://github.com/obris-dev/openmagpie/issues/69)) ([#71](https://github.com/obris-dev/openmagpie/issues/71)) ([f929967](https://github.com/obris-dev/openmagpie/commit/f9299676fba37029f8c57b6b41e2c76ce2fd026d))
* **feeds:** dry-run create reports the would-be source count ([7de4f1f](https://github.com/obris-dev/openmagpie/commit/7de4f1f2d964160fb554b4952114677b2341579a))
* **feeds:** dry-run create reports the would-be source count ([3e1d7f0](https://github.com/obris-dev/openmagpie/commit/3e1d7f0dffe9b92b89fe3b0864d62eee9b99769f))
* **feeds:** poll sources in random order, streamed ([3dcba3c](https://github.com/obris-dev/openmagpie/commit/3dcba3c83141ad85955e08796515ef9b223cf74e))
* **feeds:** poll sources in random order, streamed ([8dded5a](https://github.com/obris-dev/openmagpie/commit/8dded5ad5bca5fd68f68b9a64266338604a4ffae))
* **listeners:** list endpoint robustness (review H1, H2) ([3673f89](https://github.com/obris-dev/openmagpie/commit/3673f89c12ab3fd5b83478524ed89f47b9a9eeb3))
* **listeners:** notifier secret round-trip — kind-filtered pairing + fail-loud ([ef8b8f3](https://github.com/obris-dev/openmagpie/commit/ef8b8f32638c134328a6ecda696d47c8957f890b))
* **listeners:** resolve code-review blockers (C1/C3/H3/C2) ([87aadc3](https://github.com/obris-dev/openmagpie/commit/87aadc3c1bc399dce1efc8a262645b035a2fad98))
* **listeners:** second-review fixes + response DTOs + template file ([71b991d](https://github.com/obris-dev/openmagpie/commit/71b991dcbd9de671fa7303747630c12c2e50e62c))
* **quickstart:** default the seed backfill to 1 day ([#90](https://github.com/obris-dev/openmagpie/issues/90)) ([0360ce5](https://github.com/obris-dev/openmagpie/commit/0360ce5b86fe39e13773851bb5cc640a83142492))
* **quickstart:** fresh-DB up --wait deadlock + one-command quickstart hardening ([#75](https://github.com/obris-dev/openmagpie/issues/75)) ([305b4a6](https://github.com/obris-dev/openmagpie/commit/305b4a644bc80c6e86f71db6b92c5ccf0886688a))
* **quickstart:** shellcheck source=/dev/null so pre-commit passes on single-file edits ([4dc37e7](https://github.com/obris-dev/openmagpie/commit/4dc37e730f07d0bff026788adf2831196f6a8c5e))
* **quickstart:** silent preflight probe for ghcr.io registry access ([#88](https://github.com/obris-dev/openmagpie/issues/88)) ([7dd3f74](https://github.com/obris-dev/openmagpie/commit/7dd3f74c4b8362504a186806bd8414544f647eb1))
* **quickstart:** skip Git LFS smudge on the bootstrap clone ([#96](https://github.com/obris-dev/openmagpie/issues/96)) ([25b4019](https://github.com/obris-dev/openmagpie/commit/25b4019dfefcb396adc33afa3ad52c6041933c5d))
* **quickstart:** tell the user which LLM situation they are in at the engine prompt ([#89](https://github.com/obris-dev/openmagpie/issues/89)) ([8093171](https://github.com/obris-dev/openmagpie/commit/8093171de5e6151ca936db54f076fd873eeff04f))
* **reddit:** re-indent page-handling block inside pagination loop ([9fe47c2](https://github.com/obris-dev/openmagpie/commit/9fe47c2fd95f57da5e7bffa78d9958a38458b875))
* **reddit:** re-indent page-handling block inside the pagination loop ([b2d4619](https://github.com/obris-dev/openmagpie/commit/b2d46193d075aed65207cfb4a1cadc2e097fd4e4))
* **reddit:** swap anonymous .json for .rss Atom endpoint ([913195a](https://github.com/obris-dev/openmagpie/commit/913195a3e43b2feb2d0e2096fd84e83fa9b3f25a))
* **reddit:** swap anonymous .json for .rss Atom endpoint ([9ded590](https://github.com/obris-dev/openmagpie/commit/9ded590c15b03d1c90466c6dc669ef6951f6d084))
* **rss,reddit:** drop the bozo half of the parse gate ; it over- ([92168c3](https://github.com/obris-dev/openmagpie/commit/92168c30dc6eb123e4d70fdd6290cc9eea5b4be8))
* **rss,reddit:** raise on 200-with-HTML rate-limit / block pages ([b444d1b](https://github.com/obris-dev/openmagpie/commit/b444d1bd782434caaf2e6d42fbd748eda3c3ab8e))
* **rss:** SSRF guard at source create + connector ; stream body ([25ce480](https://github.com/obris-dev/openmagpie/commit/25ce48063c7359d1f9d293cdbdbf1f6f739a4a8b))
* **rss:** unwrap Chromium XML-viewer body from challenge bypass ([d61a098](https://github.com/obris-dev/openmagpie/commit/d61a098a0770b991a4ee7ed3a122ceff900f0a69))
* **rss:** unwrap Chromium XML-viewer body from challenge bypass ([baf0085](https://github.com/obris-dev/openmagpie/commit/baf00858718c23d906de969771e07a9ac3298653))
* **sources:** back off Reddit 429s; fail sources honestly on connector errors ([#87](https://github.com/obris-dev/openmagpie/issues/87)) ([f8043dd](https://github.com/obris-dev/openmagpie/commit/f8043ddaff94b6ac3cf69a13298c947c5b3ea977))
* **sources:** flip watermark gate to strict `<` ; factor streamed- ([c9e1f47](https://github.com/obris-dev/openmagpie/commit/c9e1f472dbca9f42b7a297b41400bc8d8d00d822))

## [Unreleased] - 2026-06-09

### Added

- Personal access tokens for headless / no-browser CLI login. Mint one on the
  server with the `issue_cli_token` management command (on the local stack:
  `make local-manage CMD="issue_cli_token --email <e> --name <n>"`), then sign in
  with `magpie auth login --token` (reads the token from piped stdin or a hidden
  prompt, never argv; persisted to `~/.magpie` at `0600`). For CI, set
  `MAGPIE_TOKEN=mgp_...` in the environment instead: it's read as an ambient credential
  on every request (precedence over a stored login, never persisted), the `GH_TOKEN`
  pattern, no login step. Tokens are hashed at rest, named,
  and individually revocable via `magpie auth token list` / `create` / `revoke` or
  `DELETE /v1/auth/cli-tokens/<id>`; a token can't mint another token (browser
  login required to create). This unblocks running magpie on a box where the
  device-flow URL (the web app on `:3001`) is not reachable.
- One-command quickstart, replacing `make quickstart` / `make local-seed`.
  `curl -fsSL https://openmagpie.ai | sh` clones the repo and runs the make-free
  installer (`scripts/quickstart/run.sh`): it checks Docker, builds the stack,
  migrates, seeds an example feed + watch, and runs one pipeline pass, so a fresh
  machine reaches a real match in one command. In a clone, run
  `./scripts/quickstart/run.sh` directly; `STARTER` / `DAYS` choose a different
  starter or backfill window. Getting-started moved out of `make` into
  `scripts/quickstart/` (POSIX `sh`, Docker the only prerequisite); `make`
  remains the dev-loop interface.
- Webhook deliveries audit: every outbound webhook call is recorded as a
  `WatchActionDelivery` (one row per HTTP attempt) with its state, HTTP status,
  method, item count, redacted target host, and the exact request body sent (no
  headers). View it with `magpie delivery list --action <action_id>` or
  `GET /v1/actions/<action_id>/deliveries`. Each run links to the call that
  carried it via `delivery_id`.
- Webhook actions support an HTTP `method` of `POST`, `PUT`, or `PATCH`
  (default `POST`).

### Changed

- Relevance engine generalized to any OpenAI-compatible `/v1` endpoint (Ollama,
  vLLM, llama.cpp, LM Studio, OpenAI, or a hosted provider), driven by the
  official `openai` client. **Breaking config rename:** `OLLAMA_URL` /
  `OLLAMA_DEFAULT_MODEL` become `ENGINE_BASE_URL` / `ENGINE_MODEL` (plus an
  optional `ENGINE_API_KEY`). To upgrade an existing install, set
  `ENGINE_BASE_URL` (e.g. `http://host.docker.internal:11434/v1`) in
  `apps/core/.env`; a missing value now fails startup with a named
  `ImproperlyConfigured` naming the old and new vars, not a raw `KeyError`.
  `ENGINE_MODEL` is optional (unset still boots, with an `engine.W001` warning).
  A data migration rewrites any stored `semantic_filter` `engine.kind: "ollama"`
  to the server default.
- CLI command tree reshaped so the structure matches how data is used, not ORM
  containment. Observability is now flat and top-level: `magpie activity
  summary` / `list` / `get` and `magpie delivery list` / `get`, each scoped by
  `--action <id>`, REPLACE the buried `magpie watch action activity` /
  `deliveries` / `delivery`. The overloaded `activity` (summary AND run log) is
  split into `activity summary` vs `activity list`. A feed's source set moves
  under a `feed source` sub-noun (`list` / `set` / `export --feed`, `delete` /
  `get <source_id>`, `template`), replacing the `feed *-sources` verbs;
  `watch action list` / `add` take `--watch <id>` instead of a positional. A
  bare positional is now always the resource's own id; a scope is a named flag.
  `delete` is the single destructive verb across every noun (the child-only
  `remove` is gone; `feed source` / `watch action` use `delete` like `feed` /
  `watch`).
  Observability views render a human table by default and emit newline-delimited
  JSON with `--jsonl`. The run audit now shows each item's title + feed name
  (joined server-side) and, for `semantic_filter` actions, the filter score and
  reason.
- New read commands for reviewing definitions: `magpie watch action get
  <action_id>` shows one action's kind + config (it was only addable / settable /
  removable before). A feed's items move to a read-only `feed item` sub-noun
  (`list --feed <id>`, `get <item_id>`; no create / edit / delete), replacing
  `magpie feed view`: `feed get` now shows the feed's definition and `feed item
  list` its content stream, so the two no longer read as synonyms.
- The webhook payload is now one self-describing shape for both instant and
  digest delivery:
  `{watch: {id, name}, action_id, delivery, window, items: [{key, source: {label, kind}, item}]}`
  (instant is a one-item batch with `window` null). Each item now carries the
  source it came from. This REPLACES the previous instant `{action_id, item}`
  and digest `{action_id, items: [{key, item}]}` shapes; receivers must adopt
  the unified shape. Delivery is
  at-least-once; receivers dedup per item on the in-body `key`.
