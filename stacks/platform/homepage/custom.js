// Hard-coded size of the data pool (tank, 3 × 10 TB RAIDZ1, fully expanded).
// The resources widget can't know it: it reads ZFS's root dataset, whose
// "total" is just the free space. Change this if disks are added or replaced.
(() => {
  const POOL_TOTAL = "20 TB";

  const apply = () => {
    for (const label of document.querySelectorAll("div")) {
      if (label.children.length || !label.textContent.startsWith("Data pool")) continue;
      for (const value of label.parentElement.querySelectorAll(".resource-value")) {
        // Edit the text node in place so React can keep updating it.
        const text = value.firstChild;
        if (text && value.nextElementSibling?.textContent === "Total" && text.nodeValue !== POOL_TOTAL) {
          text.nodeValue = POOL_TOTAL;
        }
      }
    }
  };

  new MutationObserver(apply).observe(document.body, { subtree: true, childList: true, characterData: true });
  apply();
})();
