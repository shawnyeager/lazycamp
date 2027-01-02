# Distribution Packaging Drafts

Draft recipes for third-party package managers. Nothing here is published automatically.

## 1. Arch User Repository (`lazycamp-bin`)

Files live in `packaging/aur/lazycamp-bin/` (`PKGBUILD`, `lazycamp.desktop`, `.SRCINFO`).

### First-time AUR publish
1. Ensure your SSH key is added to your AUR account at `https://aur.archlinux.org/account/`.
2. Clone the empty AUR repository and copy the files:
   ```sh
   git clone ssh://aur@aur.archlinux.org/lazycamp-bin.git /tmp/aur-lazycamp-bin
   cp packaging/aur/lazycamp-bin/PKGBUILD packaging/aur/lazycamp-bin/lazycamp.desktop /tmp/aur-lazycamp-bin/
   cd /tmp/aur-lazycamp-bin
   makepkg --printsrcinfo > .SRCINFO
   git add PKGBUILD lazycamp.desktop .SRCINFO
   git commit -m "Initial import: lazycamp-bin 1.0.1-1"
   git push -u origin master
   ```
3. Verify installation with `yay -S lazycamp-bin` or `paru -S lazycamp-bin`.

### Updating for a new release
1. Update `pkgver` and `sha256sums` in `PKGBUILD` (matching `dist/SHA256SUMS.txt` from the GitHub release).
2. Re-run `makepkg --printsrcinfo > .SRCINFO` and verify with `makepkg -f` before pushing to AUR.

---

## 2. Homebrew Tap (`shawnyeager/homebrew-tap`)

Formula lives in `packaging/homebrew/Formula/lazycamp.rb` and installs the dual-arch (`x86_64` + `aarch64`) Cosmopolitan Fat APE (`lazycamp.com`) for macOS (Apple Silicon & Intel) and Linux.

### First-time tap publish
1. Create a public GitHub repo named `shawnyeager/homebrew-tap`:
   ```sh
   gh repo create shawnyeager/homebrew-tap --public --description "Homebrew formulae for shawnyeager tools"
   ```
2. Push `Formula/lazycamp.rb`:
   ```sh
   git clone git@github.com:shawnyeager/homebrew-tap.git /tmp/homebrew-tap
   mkdir -p /tmp/homebrew-tap/Formula
   cp packaging/homebrew/Formula/lazycamp.rb /tmp/homebrew-tap/Formula/lazycamp.rb
   cd /tmp/homebrew-tap
   git add Formula/lazycamp.rb
   git commit -m "Add lazycamp 1.0.1"
   git push -u origin main
   ```
3. Users install with:
   ```sh
   brew install shawnyeager/tap/lazycamp
   ```
4. Test on macOS (or Linuxbrew) with:
   ```sh
   brew audit --strict shawnyeager/tap/lazycamp
   brew test shawnyeager/tap/lazycamp
   ```
