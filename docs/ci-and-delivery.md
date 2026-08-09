# CI and Delivery

This document records the selected continuous integration, release packaging, and delivery approach for PomotroidIntegration.

## Decision

The repository will use GitHub Actions with the .NET 10 SDK. The solution will be built on both supported operating systems:

- Windows for `Pomotroid.Agent`, which runs beside Pomotroid on the user's workstation.
- Ubuntu for `Pomotroid.Server`, which runs on the Ubuntu 24.04 server.

The project will not use Docker at this stage. Deployment will not be performed automatically by GitHub Actions. Release files will be downloaded from GitHub through a terminal and installed manually on the target machine.

This approach keeps platform compatibility visible while avoiding deployment infrastructure that the project does not yet need.

## Continuous integration

The CI workflow will run for pull requests targeting `main`, pushes to `main`, and manual invocations. It will contain two explicitly named jobs so that both can later be required by the `main` branch ruleset.

### Ubuntu job

The Ubuntu job runs on a GitHub-hosted Ubuntu runner and performs:

1. Repository checkout.
2. Installation of the repository's selected .NET 10 SDK.
3. `dotnet restore` for the solution.
4. `dotnet build --configuration Release --no-restore` for the solution.
5. `dotnet test --configuration Release --no-build` after test projects exist.

Building the complete solution on Ubuntu verifies the shared contracts and the Server's primary target platform. The Agent may also compile there while it remains platform-neutral, but that does not replace its Windows build.

### Windows job

The Windows job runs on a GitHub-hosted Windows runner and performs the same restore and Release build for the solution. Tests that exercise Agent behavior will be run in this job after the Agent test project exists.

The two jobs must remain separate rather than treating one operating system as sufficient evidence for the other.

### Test adoption

Test projects are not required merely to introduce CI. Tests will be added incrementally with implemented behavior. Until a test project exists, the corresponding CI job is a build check and must not be described as providing test coverage.

Once tests are present, the workflow will run them without requiring a separate change to the delivery model. Priority areas are transition detection, stable event identity, cancellation and reconnect behavior, retry handling, duplicate ingestion, authentication, persistence, and malformed input.

Tests in ordinary pull requests must not call the live Notion API. Notion behavior should be covered with deterministic unit tests or a local fake HTTP endpoint. A live smoke test may be introduced later as a separate manual workflow against dedicated test data.

## Dependency handling

The SDK version should be selected by a committed `global.json` so local and GitHub builds use the same .NET 10 SDK feature band. GitHub Actions should use the official .NET setup action rather than relying on whatever SDK happens to be preinstalled on a runner.

NuGet caching is optional at the start. It should be enabled only when restore duration justifies it. If locked restore is adopted, `packages.lock.json` files will be committed and CI will use `dotnet restore --locked-mode`.

Dependabot should check both NuGet dependencies and GitHub Actions versions. Dependency update pull requests must pass the same Windows and Ubuntu checks as application changes.

## Release packaging

Release packaging is separate from pull-request CI. A release workflow will run for an explicitly created version tag, or manually while the release process is being established. It will create platform-specific, Release-configuration artifacts:

- a Windows artifact for `Pomotroid.Agent`, targeting `win-x64` initially;
- an Ubuntu artifact for `Pomotroid.Server`, targeting `linux-x64` initially.

`Pomotroid.Contracts` is included through the project references and is not distributed as a separate application. Release archives and their checksums will be attached to a GitHub Release. Container images are not produced.

Whether the applications are framework-dependent or self-contained will be decided before the first operational release. Framework-dependent publishing produces smaller artifacts but requires a compatible .NET runtime on the target machine. Self-contained publishing produces larger artifacts but controls the runtime version shipped with the application.

## Manual delivery and installation

GitHub Actions stops after producing release artifacts. Installation is an operator-controlled terminal procedure on each target machine:

1. Select an explicit GitHub Release version.
2. Download the matching Windows or Ubuntu archive through the terminal.
3. Verify the published checksum.
4. Stop the existing application or service when upgrading.
5. Extract and install the new version.
6. Supply the machine's private runtime configuration.
7. Start or restart the application or service.
8. Verify startup and basic health before considering the update complete.

The exact service installation commands, filesystem locations, rollback procedure, and health check will be documented when the first deployable Agent and Server versions exist. Installation should keep the previous working release available for manual rollback.

## Configuration and secrets

The GitHub repository and its workflow definitions may be public. Runtime configuration that reveals environment details is not public and must not be committed, attached to a Release, embedded in an artifact, or printed in workflow logs.

The repository may contain only safe defaults, schemas, and clearly synthetic examples. In particular, it must not contain:

- Notion integration tokens or real database/page identifiers;
- Agent-to-Server authentication credentials;
- production connection strings;
- certificates or private keys;
- private hostnames, IP addresses, usernames, or installation-specific paths when their disclosure is not intended.

GitHub Actions secrets or environments may be used later for narrowly scoped release operations, but application runtime secrets remain on the target machines. Local development uses .NET user secrets or environment variables. Ubuntu production configuration should use protected environment files or the operating system's secret facilities, and the Windows Agent should use an equivalent protected machine-local mechanism.

Configuration examples must use unmistakably fake values. Artifact inspection must not be treated as a secret-management boundary: anything shipped in a public artifact is public.

## Repository rules

After the first workflow has completed successfully, the `main` branch ruleset should require:

- changes through pull requests;
- successful Ubuntu and Windows CI jobs;
- resolved review conversations;
- no force pushes or branch deletion.

CI workflows should grant the GitHub token only the permissions they need. The build workflow normally needs only read access to repository contents. Workflows triggered by pull requests must not expose secrets to untrusted code.

## Deferred work

The following are intentionally deferred:

- Docker images and container deployment;
- automatic deployment from GitHub Actions;
- a self-hosted runner;
- mandatory code coverage thresholds;
- live Notion tests on every pull request;
- package caching before it provides a measured benefit;
- reusable workflows before multiple workflows need the same logic.

These decisions can be revisited when deployment frequency, team size, build duration, or operational requirements provide a concrete reason.
