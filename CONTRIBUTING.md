# Contributing to Pica

## Development

- Backend: `backend/README.md`
- Job repository: `job-repository/README.md`
- Scraper: `scraper/README.md`
- Shared parsing package: `packages/jobparse/README.md`
- Shared source modules: `packages/jobsources/README.md`
- AWS deployment of the job repository: `deploy/aws/job-repository/README.md`
- Frontend: `frontend/` (`npm run dev`)

## Releases

Every merge to `main` is a release. CI tags the next semantic version (`vX.Y.Z`), publishes a
GitHub Release with generated notes, and pushes the images as `X.Y.Z`, `X.Y`, `X` (not for
0.x) and `latest`. The merged PR's label picks the bump:

| Label | Bump |
| --- | --- |
| `release:major` | breaking change: `1.4.2` to `2.0.0` |
| `release:minor` | new feature: `1.4.2` to `1.5.0` |
| `release:patch` or no label | fix: `1.4.2` to `1.4.3` |
| `skip-release` | no release (images still go to `main` and `edge`) |

The first release is `v0.1.0`. Create the labels once:

```sh
gh label create release:major --color B60205 --description "Next release bumps the major version"
gh label create release:minor --color FBCA04 --description "Next release bumps the minor version"
gh label create release:patch --color 0E8A16 --description "Next release bumps the patch version (the default)"
gh label create skip-release  --color CCCCCC --description "Merging to main cuts no release"
```

The README's animations in `docs/readme/` are the landing page's clips
(`frontend/src/landing/clips/`), converted to animated WebP at 800px wide and 10 fps:

```sh
ffmpeg -i frontend/src/landing/clips/jobs.mp4 -vf "fps=10,scale=800:-2:flags=lanczos" \
  -c:v libwebp_anim -q:v 60 -compression_level 6 -loop 0 docs/readme/jobs.webp
```
