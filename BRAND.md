# Pica brand terms

Pica's **code** is free software under the GNU Affero General Public License, version 3 or later (see [`LICENSE`](LICENSE)).

Pica's **brand is not**. The name, the magpie and the brand art are © Filip Loster, all rights reserved. The AGPL does not cover them, and AGPL section 7(e) lets a licensor decline to grant trademark rights. These terms say what you may do with the brand anyway.

## What the brand is

- The name **Pica** used for software, a service or a product, and the tagline **"Your job search organised. Fully Yours."**
- The **magpie character** in any pose, mood, scene or style, including the head-only brand mark.
- The **logo, wordmark and favicons**.
- The **brand art files** listed under [Covered files](#covered-files).

## What you may do without asking

- **Run Pica.** Install and use official releases, artwork included.
- **Modify it for yourself.** Self-host a changed copy with the brand in place, for yourself or inside your own organisation. Don't offer it to other people.
- **Refer to it.** Say truthfully that your project is "based on Pica" or "a fork of Pica", or that it works with Pica.
- **Write about it.** Show screenshots of Pica, magpie included, in articles, reviews, talks and tutorials about Pica.

## What needs written permission

- Distributing a modified version, or hosting one as a service for other people, under the Pica name or with the magpie or any other brand art.
- Using the name, the magpie or the brand art in any other product, project, merchandise, marketing or AI training set.
- Changing, redrawing or animating the magpie in new ways, or making something confusingly similar.
- Implying that Filip Loster or the Pica project made, endorses or supports your work.

## Forking

Forks are welcome. The AGPL gives you the code. Before you publish a fork, or host one for anyone but yourself:

1. Give it a new name and remove "Pica" from its UI, docs and package names. You may still say "a fork of Pica".
2. Replace or remove every file listed under Covered files, and use art of your own.
3. Keep the copyright and licence notices for the code. As the AGPL requires, offer your source to the users of your hosted version.

## Covered files

These files are brand art under these terms. They are **not** licensed under the AGPL:

- `design/`, all of it (mascot sources and concepts, rig parts, sheets, the Spine bundle, `mascot-brand-guide.md`, `mascot/prompts.md`, landing art sources and `pica_logo.png`), **except**:
  - `design/DESIGN.md`, the app's design system, and
  - the scripts (`design/**/tools/*.py` and `design/mascot/explore/backgrounds/assemble_bird.py`).

  These exceptions are covered by the AGPL.
- `frontend/public/favicon.png` and `frontend/public/apple-touch-icon.png`
- `frontend/src/assets/brand/`
- `frontend/src/mascot/rig/`: `magpie.png`, `magpie-mark.png`, `magpie.atlas` and `magpie.json` (the magpie's art and animation data)
- `frontend/src/landing/art/`
- `frontend/src/landing/clips/`: the videos and posters (`index.ts` is code, under the AGPL)
- `frontend/src/onboarding/art/`
- `docs/readme/`: the README's magpie and animations

All other code that draws or animates the magpie is covered by the AGPL, for example `frontend/src/mascot/*.tsx`, `frontend/src/mascot/spine/` and `frontend/src/mascot/rig/mark.ts`. It is only the art it draws that is reserved.

## Third-party files

Some files come from others and keep their own licences. They are covered by neither the AGPL nor these terms:

- `frontend/src/assets/fonts/TwemojiCountryFlags.woff2`: flag art from [Twemoji](https://github.com/twitter/twemoji), CC-BY 4.0. The font was built by TalkJS.
- The Vite starter files `frontend/src/assets/react.svg`, `frontend/src/assets/vite.svg`, `frontend/src/assets/hero.png` and `frontend/public/icons.svg`
- The vendored agent skills in `.github/skills/`
- Dependencies installed by npm and uv

## Asking for permission

Open an issue on the GitHub repository, saying what you would like to do.
