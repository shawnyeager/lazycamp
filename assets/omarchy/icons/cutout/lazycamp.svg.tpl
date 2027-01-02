<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>lazycamp</title>
  <desc>lazycamp in Omarchy Cutout style: a thick paper-backed terminal cockpit cutout with workspace rail, twin Basecamp hills, and a bright hill-chart summit dot.</desc>
  <!-- Chunky outer paper sticker backing -->
  <rect x="28" y="50" width="456" height="412" rx="54" fill="{{ icon_paper }}"/>
  <!-- Bold cutout terminal shell -->
  <rect x="52" y="74" width="408" height="364" rx="34" fill="{{ icon_contrast }}"/>
  <!-- Left [1]/[2] Workspace rail cutout -->
  <rect x="74" y="98" width="114" height="316" rx="18" fill="{{ icon_paper }}"/>
  <rect x="90" y="120" width="82" height="26" rx="10" fill="{{ icon_mark }}"/>
  <rect x="90" y="166" width="66" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <rect x="90" y="198" width="76" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <rect x="90" y="230" width="54" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <rect x="90" y="272" width="82" height="8" rx="4" fill="{{ icon_contrast }}"/>
  <rect x="90" y="300" width="70" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <rect x="90" y="332" width="52" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <rect x="90" y="364" width="64" height="16" rx="8" fill="{{ icon_contrast }}"/>
  <!-- Right [3] Main Basecamp hill-chart pane cutout -->
  <clipPath id="cutout-pane">
    <rect x="208" y="98" width="230" height="316" rx="18"/>
  </clipPath>
  <rect x="208" y="98" width="230" height="316" rx="18" fill="{{ icon_paper }}"/>
  <g clip-path="url(#cutout-pane)">
    <!-- Top inline tab pills -->
    <rect x="228" y="120" width="64" height="18" rx="9" fill="{{ icon_mark }}"/>
    <rect x="304" y="120" width="46" height="18" rx="9" fill="{{ icon_contrast }}"/>
    <rect x="362" y="120" width="54" height="18" rx="9" fill="{{ icon_contrast }}"/>
    <!-- Bold twin Basecamp peaks -->
    <path d="M204 334C226 286 250 256 278 258C308 260 322 308 352 306C382 304 402 200 442 198V420H204Z" fill="{{ icon_main }}"/>
    <path d="M204 334C226 286 250 256 278 258C308 260 322 308 352 306C382 304 402 200 442 198" fill="none" stroke="{{ icon_contrast }}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>
    <!-- Cutout hill-chart progress dot -->
    <circle cx="388" cy="252" r="28" fill="{{ icon_contrast }}"/>
    <circle cx="388" cy="252" r="18" fill="{{ icon_paper }}"/>
    <circle cx="388" cy="252" r="10" fill="{{ icon_mark }}"/>
  </g>
</svg>
