<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>lazycamp</title>
  <desc>lazycamp seen from the front: a dark terminal cockpit split into a workspace rail and a main Basecamp hill-chart pane, with a hard shadow.</desc>
  <defs>
    <linearGradient id="main" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="{{ icon_main }}"/>
      <stop offset="1" stop-color="{{ icon_main_end }}"/>
    </linearGradient>
    <clipPath id="pane">
      <rect x="206" y="114" width="208" height="284" rx="14"/>
    </clipPath>
  </defs>
  <g transform="translate(256 256) scale(1.2) translate(-256 -256)">
    <!-- Terminal window frame with hard drop shadow, matching Omarchy Papercraft. -->
    <rect x="76" y="92" width="360" height="328" rx="22" fill="{{ icon_shadow }}" transform="translate(0 8)"/>
    <rect x="76" y="92" width="360" height="328" rx="22" fill="{{ icon_body }}" stroke="{{ icon_edge }}" stroke-width="3"/>
    <!-- Left [1]/[2] Workspace & Projects rail. -->
    <rect x="96" y="114" width="96" height="284" rx="14" fill="none" stroke="{{ icon_edge }}" stroke-width="5"/>
    <rect x="110" y="138" width="68" height="20" rx="7" fill="{{ icon_mark }}"/>
    <g fill="{{ icon_ink }}">
      <rect x="112" y="176" width="56" height="12" rx="6"/>
      <rect x="112" y="202" width="64" height="12" rx="6"/>
      <rect x="112" y="228" width="48" height="12" rx="6"/>
    </g>
    <line x1="110" y1="264" x2="178" y2="264" stroke="{{ icon_edge }}" stroke-width="4" stroke-linecap="round"/>
    <g fill="{{ icon_ink }}" opacity=".85">
      <rect x="112" y="284" width="60" height="12" rx="6"/>
      <rect x="112" y="310" width="44" height="12" rx="6"/>
      <rect x="112" y="336" width="54" height="12" rx="6"/>
    </g>
    <!-- Right [3] Main pane with Basecamp twin peaks & hill-chart dot. -->
    <rect x="206" y="114" width="208" height="284" rx="14" fill="none" stroke="{{ icon_edge }}" stroke-width="5"/>
    <g clip-path="url(#pane)">
      <!-- Subtle top tab pills. -->
      <rect x="224" y="134" width="52" height="12" rx="6" fill="{{ icon_mark }}"/>
      <rect x="286" y="134" width="40" height="12" rx="6" fill="{{ icon_ink }}" opacity=".6"/>
      <rect x="336" y="134" width="44" height="12" rx="6" fill="{{ icon_ink }}" opacity=".4"/>
      <!-- Sweeping twin hills, echoing Basecamp's silhouette inside the TUI frame. -->
      <path d="M206 312C222 276 244 252 266 254C292 256 306 296 334 294C360 292 380 202 414 200V398H206Z" fill="url(#main)"/>
      <path d="M266 254C292 256 306 296 334 294C360 292 380 202 414 200C394 248 368 332 328 336C294 338 282 284 266 254Z" fill="{{ icon_shadow }}" opacity=".24"/>
      <!-- Active Hill Chart progress dot riding the ridge. -->
      <circle cx="368" cy="252" r="16" fill="{{ icon_shadow }}" transform="translate(0 4)"/>
      <circle cx="368" cy="252" r="16" fill="{{ icon_paper }}"/>
      <circle cx="368" cy="252" r="8" fill="{{ icon_mark }}"/>
    </g>
    <rect x="206" y="114" width="208" height="284" rx="14" fill="none" stroke="{{ icon_edge }}" stroke-width="5"/>
  </g>
</svg>
