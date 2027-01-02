class Lazycamp < Formula
  desc "Lazygit-style, keyboard-first terminal cockpit for Basecamp 5"
  homepage "https://github.com/shawnyeager/lazycamp"
  url "https://github.com/shawnyeager/lazycamp/releases/download/v1.0.1/lazycamp.com", using: :nounzip
  version "1.0.1"
  sha256 "dd2ae7c9768f93cc738465dca3d71008d2047f0808bd1c2a3f18c1888241344f"
  license "MIT"

  def install
    libexec.install "lazycamp.com"
    chmod 0755, libexec/"lazycamp.com"

    # Run the Cosmopolitan Fat APE via /bin/sh so macOS and Linux execute it
    # reliably without requiring APE binfmt_misc registration.
    (bin/"lazycamp").write <<~SH
      #!/bin/sh
      exec /bin/sh "#{libexec}/lazycamp.com" "$@"
    SH
  end

  test do
    assert_match "lazycamp #{version}", shell_output("#{bin}/lazycamp version")
  end
end
