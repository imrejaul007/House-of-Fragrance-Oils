// Keep this draft in the current tab for one handoff. Never submit on behalf of the buyer.
(() => {
  const key = "oil-launch-brief-v1";
  const form = document.querySelector("#ol-form");
  if (!form) {
    const target = document.querySelector("textarea[name=request]");
    if (!target) return;
    try {
      const draft = JSON.parse(sessionStorage.getItem(key));
      if (!draft) return;
      sessionStorage.removeItem(key);
      if (Date.now() < draft.until && draft.path === location.pathname && (!target.value || ["I would like to discuss distribution in my market.","Please help me plan my fragrance oil business from US$5,000."].includes(target.value))) {
        target.value = draft.message;
        target.dispatchEvent(new Event("input", {bubbles:true}));
      }
    } catch { /* The brief can also be pasted by hand. */ }
    return;
  }
  const status = document.querySelector("#ol-status");
  const review = document.querySelector("#ol-review");
  const send = document.querySelector("#ol-send");
  const copy = document.querySelector("#ol-copy");
  form.addEventListener("input", () => {
    review.hidden = true;
    status.textContent = "";
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const fields = new FormData(form);
    const market = fields.get("market").trim();
    if (!market) {
      status.textContent = "Please enter your city and country.";
      form.querySelector('[name=market]').focus();
      return;
    }
    const route = fields.get("route");
    const link = route === "Distribution" ? form.dataset.distributor : form.dataset.contact;
    const budget = Number(fields.get("budget")).toLocaleString("en-US");
    const message = [
      "Business launch enquiry · "+form.dataset.brand,
      route+" in "+market+" · US$"+budget+" starting budget",
      fields.get("notes").trim(),
      "Please suggest a first range, pack sizes and a quote with delivery costs.",
      route === "Distribution" ? "Please also confirm territory availability and distributor requirements." : ""
    ].filter(Boolean).join("\n");
    const draft = document.querySelector("#ol-draft");
    draft.value = message;
    send.href = link;
    send.onclick = () => {
      try {
        sessionStorage.setItem(key, JSON.stringify({path:new URL(link, location.href).pathname, message, until:Date.now()+1800000}));
      } catch { /* Copy remains available in private browsing. */ }
    };
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(message);
        status.textContent = "Brief copied. Review it in the enquiry form before sending.";
      } catch {
        draft.focus();
        draft.select();
        status.textContent = "Select Copy on your device, then paste the brief into the enquiry form.";
      }
    };
    review.hidden = false;
    status.textContent = "Your brief is ready to review. Nothing has been sent.";
    draft.focus();
  });
})();
