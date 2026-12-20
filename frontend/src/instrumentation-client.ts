// Some extensions mark the parsed HTML before React hydrates it. In development,
// remove only these known markers once, including those on Next.js wrappers.
if (
  process.env.NODE_ENV === "development" &&
  document.body?.hasAttribute("bis_register")
) {
  document.body.removeAttribute("bis_register");
  for (const name of document.body.getAttributeNames()) {
    if (
      /^__processed_[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}__$/.test(name) &&
      document.body.getAttribute(name) === "true"
    ) {
      document.body.removeAttribute(name);
    }
  }
  document.querySelectorAll('div[bis_skin_checked="1"]').forEach((element) => {
    element.removeAttribute("bis_skin_checked");
  });
}
