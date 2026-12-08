import { useEffect } from "react";

// Per-route SEO: unique title, description, canonical and social tags.
// Canonical always points at the live domain so preview builds never compete
// with production in search results.
const SITE = "https://finance.masharaskills.com";

const setMeta = (attr, key, content) => {
  let el = document.head.querySelector(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
};

export default function Seo({ title, description, path = "/", noindex = false, jsonLd = null }) {
  useEffect(() => {
    document.title = title;
    setMeta("name", "description", description);
    setMeta("name", "robots", noindex ? "noindex,follow" : "index,follow");
    setMeta("property", "og:type", "website");
    setMeta("property", "og:site_name", "Mashara Finance ERP");
    setMeta("property", "og:title", title);
    setMeta("property", "og:description", description);
    setMeta("property", "og:url", SITE + path);
    setMeta("name", "twitter:card", "summary_large_image");
    setMeta("name", "twitter:title", title);
    setMeta("name", "twitter:description", description);

    let canonical = document.head.querySelector('link[rel="canonical"]');
    if (!canonical) {
      canonical = document.createElement("link");
      canonical.setAttribute("rel", "canonical");
      document.head.appendChild(canonical);
    }
    canonical.setAttribute("href", SITE + path);
  }, [title, description, path, noindex]);

  useEffect(() => {
    if (!jsonLd) return undefined;
    const tag = document.createElement("script");
    tag.type = "application/ld+json";
    tag.textContent = JSON.stringify(jsonLd);
    document.head.appendChild(tag);
    return () => { document.head.removeChild(tag); };
  }, [jsonLd]);

  return null;
}
