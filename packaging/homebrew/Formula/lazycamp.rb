class Lazycamp < Formula
  desc "Lazygit-style, keyboard-first terminal cockpit for Basecamp"
  homepage "https://github.com/shawnyeager/lazycamp"
  url "https://github.com/shawnyeager/lazycamp/releases/download/v1.0.2/lazycamp.com", using: :nounzip
  version "1.0.2"
  sha256 "30e79fc6e2e302be4125ff852b0339a023f83adcc30c207fe4742c07f42709c1"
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
