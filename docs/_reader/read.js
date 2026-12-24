"use strict";

const byId = id => document.getElementById(id);
const article = byId("page");
const query = byId("query");
const library = byId("library");
const results = byId("results");
const browse = byId("browse");
const pages = new Map();
const groups = new Map();
const resources = [];
const normalize = s => s.replace(/\s+/g, " ").trim().toLowerCase().replaceAll("ё", "е");
let current;

function element(tag, text, parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

// Templates keep images and tables inert until their page is opened. Everything
// is in the checkout, so no server or fetch permission is needed for file URLs.
for (const template of document.querySelectorAll("template[data-page]")) {
  const {page, section} = template.dataset;
  const title = template.dataset.title || template.content.querySelector("h1").textContent;
  const item = {
    template, page, title, section, href: "#" + encodeURI(page),
    label: normalize(title + " " + page),
    text: normalize(template.content.textContent)
  };
  pages.set(page, item);
  if (!groups.has(section)) groups.set(section, []);
  groups.get(section).push(item);
}

// Make a search for a report or replay open the file in one click.
for (const link of pages.get("CATALOG.md").template.content.querySelectorAll("li > a")) {
  const href = link.getAttribute("href");
  if (href.startsWith("#")) continue;
  const page = decodeURI(href);
  const title = link.textContent;
  resources.push({page, title, href, label: normalize(title + " " + page), text: ""});
}

function addLink(parent, item) {
  const link = element("a", item.title, parent);
  link.href = item.href;
  element("small", item.page, link);
  if (item === current) link.setAttribute("aria-current", "page");
}

function search() {
  results.replaceChildren();
  library.scrollTop = 0;
  const term = normalize(query.value);
  if (!term) {
    byId("matches").textContent = "Страниц · " + pages.size;
    for (const [section, entries] of groups) {
      const group = element("details", "", results);
      const summary = element("summary", section, group);
      element("small", entries.length, summary);
      group.open = current.section === section;
      for (const item of entries) addLink(group, item);
    }
    return;
  }
  const words = term.split(" ");
  const found = [];
  for (const item of [...pages.values(), ...resources]) {
    if (!words.every(word => item.label.includes(word) || item.text.includes(word))) continue;
    const score = words.filter(word => item.label.includes(word)).length +
      (item.label.includes(term) ? 2 : 0) + (item.page.toLowerCase() === term ? 4 : 0);
    found.push({item, score});
  }
  found.sort((a, b) => b.score - a.score);
  byId("matches").textContent = "Найдено · " + found.length;
  if (!found.length) element("p", "Попробуйте сократить запрос или ввести имя файла.", results);
  for (const {item} of found) addLink(results, item);
}

function mobileSearch(open) {
  browse.setAttribute("aria-expanded", String(open));
  browse.textContent = open ? "Закрыть" : "Поиск";
  library.classList.toggle("visible", open);
  if (open) query.focus();
}

function startSearch() {
  mobileSearch(true);
  query.select();
}

function navigate() {
  const [, page, anchor] = location.hash.split("#");
  let name, fragment;
  try {
    name = decodeURIComponent(page || "README.md");
    fragment = decodeURIComponent(anchor || "");
  } catch {
    name = "README.md";
  }
  const item = pages.get(name) || pages.get("README.md");
  if (current !== item) {
    current = item;
    document.title = item.title + " · Документация";
    byId("section").textContent = item.section;
    byId("raw").textContent = item.page;
    byId("raw").href = encodeURI(item.page);
    article.replaceChildren(item.template.content.cloneNode(true));
    for (const table of article.querySelectorAll("table")) {
      const box = document.createElement("div");
      box.className = "table";
      table.replaceWith(box);
      box.append(table);
    }
    const outline = byId("outline");
    outline.replaceChildren();
    const headings = article.querySelectorAll("h2");
    if (headings.length) element("p", "На этой странице", outline).className = "eyebrow";
    for (const head of headings) {
      element("a", head.textContent, outline).href = "#" + encodeURI(item.page) + "#" + head.id;
    }
    search();
    const active = results.querySelector("[aria-current]");
    if (active && active.getBoundingClientRect().bottom > innerHeight) {
      library.scrollTop = active.getBoundingClientRect().top - innerHeight / 2;
    }
  }
  mobileSearch(false);
  const target = fragment && article.querySelector("#" + CSS.escape(fragment));
  if (target) {
    for (let node = target.parentElement; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") node.open = true;
    }
    target.scrollIntoView();
  } else {
    window.scrollTo(0, 0);
  }
  article.focus({preventScroll: true});
}

query.addEventListener("input", search);
article.addEventListener("click", event => {
  if (event.target.closest('a[href="index.html"]') && !event.ctrlKey && !event.metaKey) {
    event.preventDefault();
    startSearch();
  }
});
browse.addEventListener("click", () => mobileSearch(!library.classList.contains("visible")));
results.addEventListener("click", event => {
  if (event.target.closest("a")) mobileSearch(false);
});
document.addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key === "/" && event.target !== query) {
    event.preventDefault();
    startSearch();
  } else if (event.key === "Escape") {
    event.preventDefault();
    query.value = "";
    search();
    mobileSearch(false);
    article.focus({preventScroll: true});
  } else if (event.key === "Enter" && event.target === query && query.value.trim()) {
    results.querySelector("a")?.click();
  }
});
window.addEventListener("hashchange", navigate);
navigate();
