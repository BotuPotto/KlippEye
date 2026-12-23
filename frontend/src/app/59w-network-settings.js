/* ============================================================================
   59w · SETTINGS: ADDRESSES
   The addresses of the Raspberry at home and through ZeroTier.
   ========================================================================== */

/* ---- Addresses ---- */
const cleanHostOrEmpty = (value) => (typeof value === "string" && value.trim() === "" ? "" : cleanHost(value));

const APP_ADDRESSES_NOTES = {
  browser: tx("The Android app connects to these same addresses: every change applies from its next start."),
  refused: tx("The app did not accept these addresses: they must be private network addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x, ZeroTier). The last accepted pair will be used."),
  ok: tx("The Android app will use these addresses at its next start."),
  waiting: tx("The Android app uses the addresses saved on the Raspberry: it gets them as soon as they are known."),
};

/** What the Android app does with the addresses above (app/16-settings.js tells it about them). */
function AppAddressesNote({ state }) {
  const note = APP_ADDRESSES_NOTES[state] || APP_ADDRESSES_NOTES.browser;
  if (state === "ok") return h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), note);
  return h("p", { className: cx("set-group__note", state === "refused" && "set-group__note--warn") }, note);
}

function NetworkPage() {
  const { settings, update } = useSettings();
  const { localIp, externalIp, route } = settings.network;
  const using = pickCameraHost(settings);
  const routes = [
    { id: "auto", label: tx("Automatic"), detail: tx("The one of the network you opened the dashboard from") },
    { id: "local", label: tx("Always local"), detail: localIp || tx("not set: this address") },
    { id: "external", label: tx("Always external"), detail: externalIp || tx("not set: this address") },
  ];
  return h(
    React.Fragment,
    null,
    h(
      SettingsGroup,
      { title: tx("Addresses of the Raspberry"), help: ["network", "what"], note: tx("Only the address, without http:// and without port (unless the camera is on a port other than 80). Empty: the address you opened the dashboard at.") },
      h(TextSetting, {
        label: tx("Local IP (home network)"),
        value: localIp,
        validate: cleanHostOrEmpty,
        error: tx("Not a valid address (example: 192.168.1.17)"),
        placeholder: tx("example: 192.168.1.17"),
        inputMode: "decimal",
        onCommit: (value) => update((draft) => (draft.network.localIp = value)),
      }),
      h(TextSetting, {
        label: tx("External IP (ZeroTier, VPN)"),
        value: externalIp,
        validate: cleanHostOrEmpty,
        error: tx("Not a valid address (example: 172.25.10.20)"),
        placeholder: tx("only with ZeroTier, Tailscale or a VPN"),
        inputMode: "decimal",
        onCommit: (value) => update((draft) => (draft.network.externalIp = value)),
      }),
    ),
    h(SettingsGroup, { title: tx("For the camera use") }, h(ChoiceRows, { label: tx("Camera address"), options: routes, value: route, onChange: (id) => update((draft) => (draft.network.route = id)) })),
    h("div", { className: "set-status set-status--ok" }, h("span", { className: "set-status__dot" }), using.side === "same" ? tx("The camera now uses the address of this page: {host}", { host: using.host }) : using.side === "local" ? tx("The camera now uses the local address {host}", { host: using.host }) : tx("The camera now uses the external address {host}", { host: using.host })),
    h(AppAddressesNote, { state: appAddressesState(settings) }),
    h(ZeroTierGuide),
  );
}

/**
 * 1.113: how to reach the printer from outside home with ZeroTier, step by step (free for up to 10 devices). The
 * steps follow the guide of Pi My Life Up, credited with its link.
 */
const ZEROTIER_SOURCE = "https://pimylifeup.com/raspberry-pi-zerotier/";
const ZEROTIER_INSTALL = [
  "sudo apt update",
  "curl https://raw.githubusercontent.com/zerotier/ZeroTierOne/master/doc/contact%40zerotier.com.gpg | gpg --dearmor | sudo tee /usr/share/keyrings/zerotierone-archive-keyring.gpg >/dev/null",
  "RELEASE=$(lsb_release -cs)",
  'echo "deb [signed-by=/usr/share/keyrings/zerotierone-archive-keyring.gpg] http://download.zerotier.com/debian/$RELEASE $RELEASE main" | sudo tee /etc/apt/sources.list.d/zerotier.list',
  "sudo apt update",
  "sudo apt install -y zerotier-one",
].join("\n");

function ZeroTierGuide() {
  const step = (n, title, ...body) =>
    h("li", { className: "zt-step", "data-zt-step": n }, h("div", { className: "zt-step__title" }, title), ...body);
  const p = (text) => h("p", { className: "zt-step__text" }, text);
  return h(
    "details",
    { className: "zt-guide", "data-zerotier-guide": "" },
    h("summary", { className: "zt-guide__summary" }, h(Icons.Network, { size: 18 }), h("span", null, tx("From outside home with ZeroTier: the guide"))),
    h(
      "div",
      { className: "zt-guide__body" },
      p(tx("ZeroTier joins the Raspberry, your phone and your computer in a private network of their own, wherever they are: the dashboard opens from outside home as it does at home. Free for up to 10 devices.")),
      h(
        "ol",
        { className: "zt-steps" },
        step(1, tx("Create the network"), p(tx("On central.zerotier.com make a free account, name an organization and choose the free plan (10 devices, one network). The network is already there: open «Networks», open it and copy its «Network ID» (16 letters and digits), needed below. An older account can go on at my.zerotier.com."))),
        step(
          2,
          tx("Install ZeroTier on the Raspberry"),
          p(tx("Open a terminal on the Raspberry (SSH) and run these commands one after the other:")),
          h(CodeBlock, { code: ZEROTIER_INSTALL, lang: "bash" }),
        ),
        step(
          3,
          tx("Join the network"),
          p(tx("Put your Network ID in place of NETWORK_ID; the answer is «200 join OK».")),
          h(CodeBlock, { code: "sudo zerotier-cli join NETWORK_ID", lang: "bash" }),
        ),
        step(
          4,
          tx("Let the Raspberry in"),
          p(tx("On central.zerotier.com open the network. Under «Member Devices», tap the three dots on the Raspberry's line and choose «Authorize». Its address is the «ZT IP» on the same page (for example 172.25.10.20). To check it from the Raspberry:")),
          h(CodeBlock, { code: "sudo zerotier-cli listnetworks", lang: "bash" }),
        ),
        step(5, tx("Add the phone and the computer"), p(tx("Install the «ZeroTier One» app (Android, iPhone, Windows, macOS), join the same Network ID, then authorize them too, as in step 4."))),
        step(6, tx("Tell KlippEye"), p(tx("Write the Raspberry's ZeroTier address in «External IP (ZeroTier, VPN)» above. With «Camera address: Automatic» the camera picks the right one by itself, at home and outside."))),
      ),
      h(
        "p",
        { className: "oui-caption zt-guide__credit" },
        tx("Steps based on the guide «Running ZeroTier on the Raspberry Pi» by Pi My Life Up:") + " ",
        h("a", { href: ZEROTIER_SOURCE, target: "_blank", rel: "noopener noreferrer" }, "pimylifeup.com"),
      ),
    ),
  );
}
