// Google Ads conversion reporting. IDs come from the Google Ads account itself.
const SEND_TO = {
  SIGNUP: "AW-18614156731/0uTeCNLTsMUdELv79atF",
  PURCHASE: "AW-18614156731/YWddCOHZsMUdELv79atF",
};

/** Tell Google Ads one conversion happened. Call it only after the action succeeded. */
export function reportConversion(category, details = {}) {
  if (typeof window.gtag !== "function" || !SEND_TO[category]) return;
  window.gtag("event", "conversion", { send_to: SEND_TO[category], ...details });
}
