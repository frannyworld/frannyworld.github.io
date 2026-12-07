// Click an artwork to see it large. Arrow keys move, Esc closes.
(function () {
  var links = Array.prototype.slice.call(document.querySelectorAll("a[data-view]"));
  if (!links.length || !window.HTMLDialogElement) return;

  var box = document.createElement("dialog");
  box.innerHTML =
    '<img alt=""><p></p>' +
    '<button class="close" aria-label="Close">×</button>' +
    '<button class="previous" aria-label="Previous">‹</button>' +
    '<button class="next" aria-label="Next">›</button>';
  document.body.appendChild(box);
  var picture = box.querySelector("img");
  var text = box.querySelector("p");
  var index = 0;

  function show(i) {
    index = (i + links.length) % links.length;
    var link = links[index];
    picture.src = link.getAttribute("href");
    picture.alt = link.dataset.caption || "artwork";
    text.textContent = [link.dataset.caption, link.dataset.note].filter(Boolean).join("\n");
  }

  links.forEach(function (link, i) {
    link.addEventListener("click", function (event) {
      if (event.metaKey || event.ctrlKey) return;
      event.preventDefault();
      show(i);
      box.showModal();
    });
  });
  box.querySelector(".close").onclick = function () { box.close(); };
  box.querySelector(".previous").onclick = function () { show(index - 1); };
  box.querySelector(".next").onclick = function () { show(index + 1); };
  box.addEventListener("keydown", function (event) {
    if (event.key === "ArrowLeft") show(index - 1);
    if (event.key === "ArrowRight") show(index + 1);
  });
})();
