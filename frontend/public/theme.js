try {
  const { dataset } = document.documentElement;
  const mode = localStorage.getItem("iris-appearance");
  if (["dark", "light", "system"].includes(mode)) dataset.theme = mode;
  if (localStorage.getItem("iris-visual") === "monochrome")
    dataset.visualStyle = "monochrome";
} catch {}
