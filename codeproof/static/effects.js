// CodeProof 3D AI Cybersecurity Dashboard interactions & Canvas visualizations.
// Strict CSP-safe: no inline styles, no eval, respects prefers-reduced-motion.
(function () {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 1. Mobile sidebar toggle
  const sidebar = document.getElementById("sidebar");
  const toggle = document.getElementById("sidebar-toggle");
  if (sidebar && toggle) {
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    document.addEventListener("click", (e) => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && e.target !== toggle) {
        sidebar.classList.remove("open");
      }
    });
  }

  // 2. Scroll reveal
  const revealed = document.querySelectorAll(".reveal");
  if (reduce || !("IntersectionObserver" in window)) {
    revealed.forEach((el) => el.classList.add("in"));
  } else {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("in");
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.08 });
    revealed.forEach((el, i) => {
      el.style.setProperty("--delay", `${Math.min(i, 6) * 65}ms`);
      observer.observe(el);
    });
  }

  // 3. 3D cursor parallax tilt on cards
  if (!reduce && window.matchMedia("(hover: hover)").matches) {
    document.querySelectorAll(".tilt").forEach((card) => {
      const strength = Number(card.dataset.tilt || 6);
      card.addEventListener("pointermove", (e) => {
        const box = card.getBoundingClientRect();
        const x = (e.clientX - box.left) / box.width;
        const y = (e.clientY - box.top) / box.height;
        card.style.setProperty("--ry", `${(x - 0.5) * strength}deg`);
        card.style.setProperty("--rx", `${(0.5 - y) * strength}deg`);
        card.style.setProperty("--mx", `${x * 100}%`);
        card.style.setProperty("--my", `${y * 100}%`);
      });
      card.addEventListener("pointerleave", () => {
        card.style.setProperty("--rx", "0deg");
        card.style.setProperty("--ry", "0deg");
      });
    });
  }

  // 4. Count-up numbers & circular holographic rings
  document.querySelectorAll("[data-count]").forEach((el) => {
    const target = Number(el.dataset.count);
    const suffix = el.dataset.suffix ?? "%";
    if (reduce || !target) return;
    const start = performance.now();
    const duration = 1100;
    const tick = (now) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = `${Math.round(target * eased)}${suffix}`;
      if (p < 1) requestAnimationFrame(tick);
    };
    el.textContent = `0${suffix}`;
    requestAnimationFrame(tick);
  });

  document.querySelectorAll(".ring-val[data-pct]").forEach((ring) => {
    const pct = Math.max(0, Math.min(100, Number(ring.dataset.pct || 0)));
    const circ = 289;
    requestAnimationFrame(() => {
      ring.style.strokeDashoffset = String(circ - (circ * pct) / 100);
    });
  });

  // 5. Ambient floating particles background
  const bg = document.getElementById("bg-particles");
  if (bg && !reduce) {
    const ctx = bg.getContext("2d");
    let w = 0, h = 0;
    const dots = Array.from({ length: 42 }, () => ({
      x: Math.random(), y: Math.random(),
      vx: (Math.random() - 0.5) * 0.00025,
      vy: (Math.random() - 0.5) * 0.00025,
      r: 1 + Math.random() * 1.6,
      c: Math.random() > 0.5 ? "34, 211, 238" : "121, 87, 255",
    }));
    const resize = () => {
      w = bg.width = window.innerWidth;
      h = bg.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", resize);
    const drawBg = () => {
      ctx.clearRect(0, 0, w, h);
      for (const d of dots) {
        d.x = (d.x + d.vx + 1) % 1;
        d.y = (d.y + d.vy + 1) % 1;
        ctx.beginPath();
        ctx.arc(d.x * w, d.y * h, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${d.c}, 0.45)`;
        ctx.fill();
      }
      requestAnimationFrame(drawBg);
    };
    requestAnimationFrame(drawBg);
  }

  // 6. Hero 3D Holographic Blockchain Sphere
  const sphere = document.getElementById("holo-sphere");
  if (sphere) {
    const ctx = sphere.getContext("2d");
    const pts = [];
    const latSteps = 7, lonSteps = 12;
    for (let i = 1; i < latSteps; i++) {
      const phi = (Math.PI * i) / latSteps;
      for (let j = 0; j < lonSteps; j++) {
        const theta = (2 * Math.PI * j) / lonSteps;
        pts.push({
          x: Math.sin(phi) * Math.cos(theta),
          y: Math.cos(phi),
          z: Math.sin(phi) * Math.sin(theta),
        });
      }
    }
    const outerNodes = Array.from({ length: 8 }, (_, k) => {
      const a = (k / 8) * Math.PI * 2;
      return { x: Math.cos(a) * 1.48, y: Math.sin(a * 2) * 0.42, z: Math.sin(a) * 1.48 };
    });
    const packets = outerNodes.map((_, i) => ({ from: i, to: (i + 3) % outerNodes.length, t: i / 8 }));
    let mx = 0, my = 0, angle = 0;
    sphere.addEventListener("pointermove", (e) => {
      const r = sphere.getBoundingClientRect();
      mx = ((e.clientX - r.left) / r.width - 0.5) * 0.6;
      my = ((e.clientY - r.top) / r.height - 0.5) * 0.4;
    });

    const project = (p, w, h, scale, rotY, rotX) => {
      const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const cosX = Math.cos(rotX), sinX = Math.sin(rotX);
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      const persp = 3.2 / (3.2 - z2);
      return { x: w / 2 + x1 * scale * persp, y: h / 2 + y2 * scale * persp, z: z2, s: persp };
    };

    const renderSphere = () => {
      const box = sphere.getBoundingClientRect();
      if (sphere.width !== Math.round(box.width) || sphere.height !== Math.round(box.height)) {
        sphere.width = Math.max(300, Math.round(box.width));
        sphere.height = Math.max(260, Math.round(box.height));
      }
      const w = sphere.width, h = sphere.height;
      const scale = Math.min(w, h) * 0.27;
      ctx.clearRect(0, 0, w, h);
      if (!reduce) angle += 0.0055;

      // Glowing orbital rings
      for (const tiltRing of [-0.35, 0.42]) {
        ctx.beginPath();
        for (let a = 0; a <= 64; a++) {
          const th = (a / 64) * Math.PI * 2;
          const rp = project({ x: Math.cos(th) * 1.25, y: Math.sin(th) * Math.sin(tiltRing) * 1.25, z: Math.sin(th) * 1.25 }, w, h, scale, angle * 0.8 + mx, 0.25 + my);
          if (a === 0) ctx.moveTo(rp.x, rp.y); else ctx.lineTo(rp.x, rp.y);
        }
        ctx.strokeStyle = tiltRing > 0 ? "rgba(34, 211, 238, 0.25)" : "rgba(121, 87, 255, 0.28)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }

      // Sphere lattice
      const proj = pts.map((p) => project(p, w, h, scale, angle + mx, 0.22 + my));
      for (let i = 0; i < proj.length; i++) {
        const a = proj[i];
        const nextLon = proj[i - (i % lonSteps) + ((i + 1) % lonSteps)];
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(nextLon.x, nextLon.y);
        ctx.strokeStyle = a.z > 0 ? "rgba(57, 139, 255, 0.34)" : "rgba(121, 87, 255, 0.14)";
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(a.x, a.y, a.z > 0 ? 2.1 : 1.2, 0, Math.PI * 2);
        ctx.fillStyle = a.z > 0 ? "#22D3EE" : "rgba(121, 87, 255, 0.5)";
        ctx.fill();
      }

      // Outer blockchain nodes + luminous links + travelling data packets
      const oProj = outerNodes.map((p) => project(p, w, h, scale, -angle * 0.5 + mx, 0.18 + my));
      for (let i = 0; i < oProj.length; i++) {
        const a = oProj[i], b = oProj[(i + 1) % oProj.length];
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.strokeStyle = "rgba(34, 211, 238, 0.22)";
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      for (const pk of packets) {
        if (!reduce) pk.t = (pk.t + 0.008) % 1;
        const a = oProj[pk.from], b = oProj[pk.to];
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.strokeStyle = "rgba(121, 87, 255, 0.18)";
        ctx.stroke();
        const px = a.x + (b.x - a.x) * pk.t;
        const py = a.y + (b.y - a.y) * pk.t;
        ctx.beginPath();
        ctx.arc(px, py, 3, 0, Math.PI * 2);
        ctx.fillStyle = "#22D3EE";
        ctx.fill();
      }
      for (const n of oProj) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, 5, 0, Math.PI * 2);
        ctx.fillStyle = "#7957FF";
        ctx.fill();
        ctx.strokeStyle = "#22D3EE";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
      if (!reduce) requestAnimationFrame(renderSphere);
    };
    renderSphere();
  }

  // 7. Drag-and-drop upload & live syntax-highlighted code workspace
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("workspace-files");
  const fileStatus = document.getElementById("drop-status");
  if (dropzone && fileInput) {
    const showFiles = (files) => {
      if (!fileStatus || !files.length) return;
      fileStatus.textContent = `${files.length} file(s) staged: ${Array.from(files).slice(0, 3).map((f) => f.name).join(", ")}${files.length > 3 ? "…" : ""}`;
    };
    fileInput.addEventListener("change", () => showFiles(fileInput.files));
    ["dragenter", "dragover"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    }));
    ["dragleave", "drop"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    }));
    dropzone.addEventListener("drop", (e) => {
      if (!e.dataTransfer || !e.dataTransfer.files.length) return;
      fileInput.files = e.dataTransfer.files;
      showFiles(fileInput.files);
    });
  }

  const editor = document.getElementById("code-editor");
  const preview = document.getElementById("code-preview");
  const langSelect = document.getElementById("lang-select");
  if (editor && preview) {
    const kwRe = /\b(def|class|return|if|elif|else|for|while|import|from|function|const|let|var|public|private|static|void|int|struct|contract|mapping|emit|require|revert)\b/g;
    const renderHighlight = () => {
      preview.textContent = "";
      const lines = editor.value.split("\n");
      lines.forEach((line, idx) => {
        const parts = line.split(/(\b(?:def|class|return|if|elif|else|for|while|import|from|function|const|let|var|public|private|static|void|int|struct|contract|mapping|emit|require|revert)\b|"[^"]*"|'[^']*'|#.*$|\/\/.*$|\b\d+\b)/g);
        parts.forEach((part) => {
          if (!part) return;
          const span = document.createElement("span");
          if (/^(#|\/\/)/.test(part)) span.className = "tok-com";
          else if (/^["']/.test(part)) span.className = "tok-str";
          else if (/^\d+$/.test(part)) span.className = "tok-num";
          else if (kwRe.test(part)) { kwRe.lastIndex = 0; span.className = "tok-kw"; }
          span.textContent = part;
          preview.appendChild(span);
        });
        if (idx < lines.length - 1) preview.appendChild(document.createTextNode("\n"));
      });
    };
    editor.addEventListener("input", renderHighlight);
    if (langSelect) langSelect.addEventListener("change", renderHighlight);
    renderHighlight();

    const liveBar = document.getElementById("ast-live-stats");
    if (liveBar && liveBar.dataset.previewUrl) {
      const tokEl = document.getElementById("ast-token-count");
      const kgEl = document.getElementById("ast-kgram-count");
      const hashEl = document.getElementById("ast-struct-hash");
      const csrfMeta = document.querySelector('meta[name="csrf-token"]');
      let timer = null;
      const runPreview = async () => {
        try {
          const res = await fetch(liveBar.dataset.previewUrl, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRF-Token": csrfMeta ? csrfMeta.content : "",
            },
            body: JSON.stringify({
              language: langSelect ? langSelect.value : "python",
              code: editor.value,
            }),
          });
          const data = await res.json();
          if (!res.ok) {
            if (tokEl) tokEl.textContent = data.error || "Parse error";
            if (kgEl) kgEl.textContent = "Winnowed k-grams: —";
            if (hashEl) hashEl.textContent = "structural: —";
            return;
          }
          if (tokEl) tokEl.textContent = `AST Tokens: ${data.token_count}`;
          if (kgEl) kgEl.textContent = `Winnowed k-grams: ${data.kgram_count}`;
          if (hashEl) hashEl.textContent = data.structural_hash ? `structural: ${data.structural_hash}…` : "structural: —";
        } catch (_err) {
          // Keep UI quiet on transient network errors.
        }
      };
      const schedulePreview = () => {
        clearTimeout(timer);
        timer = setTimeout(runPreview, 260);
      };
      editor.addEventListener("input", schedulePreview);
      if (langSelect) langSelect.addEventListener("change", runPreview);
      runPreview();
    }
  }

  // 8. Interactive 3D Tree-sitter AST Canvas
  const astCanvas = document.getElementById("ast-canvas");
  if (astCanvas) {
    const ctx = astCanvas.getContext("2d");
    const samples = {
      python: ["Module", ["FunctionDef: verify_sig", "Parameters: (digest, owner)", "Call: keccak256()", "Return: bool"], ["FunctionDef: winnow", "Loop: k=10 tokens", "Window: w=4", "Yield: fingerprint"]],
      java: ["Program", ["ClassDecl: Registry", "Method: reveal()", "Call: commitmentFor()", "Emit: ProjectRegistered"], ["Method: transfer", "Check: msg.sender", "Assign: owner", "Return: void"]],
      javascript: ["Program", ["AsyncFn: registerCode", "Await: eth_requestAccounts", "Call: prepareCommit()", "Send: eth_sendTransaction"], ["Fn: buildProof", "Hash: leafHash()", "Loop: merkleSiblings", "Return: proofJson"]],
      c: ["TranslationUnit", ["Struct: Record", "Field: bytes32 digest", "Field: uint64 timestamp", "Field: address owner"], ["Fn: hash_chunk", "Loop: i < len", "Mix: xor_shift()", "Return: uint64"]],
      cpp: ["TranslationUnit", ["Namespace: codeproof", "Class: Fingerprinter", "Method: extractAst()", "Return: vector<hash>"], ["Method: jaccard", "SetIntersect", "SetUnion", "Return: double"]],
    };
    let currentLang = "python";
    let collapsed = new Set();
    let t = 0;
    document.querySelectorAll("[data-ast-lang]").forEach((btn) => {
      btn.addEventListener("click", () => {
        currentLang = btn.dataset.astLang;
        collapsed.clear();
        document.querySelectorAll("[data-ast-lang]").forEach((b) => b.classList.toggle("active", b === btn));
      });
    });
    astCanvas.addEventListener("click", () => {
      if (collapsed.has(0)) collapsed.delete(0); else collapsed.add(0);
    });

    const drawAst = () => {
      const box = astCanvas.getBoundingClientRect();
      if (astCanvas.width !== Math.round(box.width)) astCanvas.width = Math.max(320, Math.round(box.width));
      astCanvas.height = 330;
      const w = astCanvas.width, h = astCanvas.height;
      ctx.clearRect(0, 0, w, h);
      if (!reduce) t += 0.02;
      const tree = samples[currentLang] || samples.python;
      const rootX = w / 2 + Math.sin(t) * 6, rootY = 46;
      const branches = tree.slice(1);
      branches.forEach((branch, bi) => {
        const bx = (w / (branches.length + 1)) * (bi + 1);
        const by = 135 + Math.cos(t + bi) * 5;
        ctx.beginPath();
        ctx.moveTo(rootX, rootY);
        ctx.lineTo(bx, by);
        ctx.strokeStyle = bi === 0 ? "#22D3EE" : "#7957FF";
        ctx.lineWidth = 2;
        ctx.stroke();

        if (!collapsed.has(bi)) {
          const leaves = branch.slice(1);
          leaves.forEach((leaf, li) => {
            const lx = bx + (li - (leaves.length - 1) / 2) * Math.min(130, w / 6);
            const ly = 250 + Math.sin(t + li + bi) * 4;
            ctx.beginPath();
            ctx.moveTo(bx, by);
            ctx.lineTo(lx, ly);
            ctx.strokeStyle = "rgba(34, 211, 238, 0.45)";
            ctx.lineWidth = 1.4;
            ctx.stroke();

            ctx.fillStyle = "#101828";
            ctx.strokeStyle = li % 2 === 0 ? "#22D3EE" : "#7957FF";
            ctx.beginPath();
            ctx.roundRect(lx - 54, ly - 15, 108, 30, 8);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = "#F8FAFC";
            ctx.font = "11px Consolas, monospace";
            ctx.textAlign = "center";
            ctx.fillText(leaf.slice(0, 16), lx, ly + 4);
          });
        }
        ctx.fillStyle = "#162038";
        ctx.strokeStyle = "#22D3EE";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.roundRect(bx - 88, by - 17, 176, 34, 9);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#F8FAFC";
        ctx.font = "bold 12px Segoe UI, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(branch[0], bx, by + 4);
      });
      ctx.fillStyle = "#7957FF";
      ctx.strokeStyle = "#22D3EE";
      ctx.beginPath();
      ctx.roundRect(rootX - 72, rootY - 18, 144, 36, 10);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#FFFFFF";
      ctx.font = "bold 13px Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(`${currentLang.toUpperCase()} · ${tree[0]}`, rootX, rootY + 5);
      if (!reduce) requestAnimationFrame(drawAst);
    };
    drawAst();
  }

  // 9. Ownership Transfer Wallet Network Canvas
  const ownCanvas = document.getElementById("ownership-canvas");
  if (ownCanvas) {
    const ctx = ownCanvas.getContext("2d");
    let p = 0;
    const drawOwn = () => {
      const box = ownCanvas.getBoundingClientRect();
      if (ownCanvas.width !== Math.round(box.width)) ownCanvas.width = Math.max(320, Math.round(box.width));
      ownCanvas.height = 240;
      const w = ownCanvas.width, h = ownCanvas.height;
      ctx.clearRect(0, 0, w, h);
      if (!reduce) p = (p + 0.008) % 1;
      const nodes = [
        { x: w * 0.18, y: h * 0.5, label: "Original Registrant", sub: "0x36d6…6620e", color: "#7957FF" },
        { x: w * 0.5, y: h * 0.45, label: "CodeProofRegistry", sub: "Sepolia Contract", color: "#22D3EE" },
        { x: w * 0.82, y: h * 0.5, label: "Current Owner", sub: "Verified On-Chain", color: "#10B981" },
      ];
      ctx.beginPath();
      ctx.moveTo(nodes[0].x, nodes[0].y);
      ctx.quadraticCurveTo(w * 0.34, h * 0.22, nodes[1].x, nodes[1].y);
      ctx.quadraticCurveTo(w * 0.66, h * 0.22, nodes[2].x, nodes[2].y);
      ctx.strokeStyle = "rgba(34, 211, 238, 0.45)";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Travelling token packet
      const tx = nodes[0].x + (nodes[2].x - nodes[0].x) * p;
      const ty = h * 0.5 - Math.sin(p * Math.PI) * (h * 0.18);
      ctx.beginPath();
      ctx.arc(tx, ty, 5, 0, Math.PI * 2);
      ctx.fillStyle = "#22D3EE";
      ctx.fill();

      for (const n of nodes) {
        ctx.fillStyle = "#101828";
        ctx.strokeStyle = n.color;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(n.x - 76, n.y - 32, 152, 64, 12);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#F8FAFC";
        ctx.font = "bold 12px Segoe UI, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(n.label, n.x, n.y - 4);
        ctx.fillStyle = "#94A3B8";
        ctx.font = "11px Consolas, monospace";
        ctx.fillText(n.sub, n.x, n.y + 15);
      }
      if (!reduce) requestAnimationFrame(drawOwn);
    };
    drawOwn();
  }

  // 10. Daylight / Dark theme toggle (projector-friendly)
  const themeBtn = document.getElementById("theme-toggle");
  const applyTheme = (mode) => {
    const isLight = mode === "light";
    document.body.classList.toggle("light-theme", isLight);
    if (themeBtn) themeBtn.textContent = isLight ? "☾" : "☀";
  };
  try {
    applyTheme(localStorage.getItem("codeproof-theme") || "dark");
  } catch (_err) {
    applyTheme("dark");
  }
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.body.classList.contains("light-theme") ? "dark" : "light";
      applyTheme(next);
      try { localStorage.setItem("codeproof-theme", next); } catch (_err) {}
    });
  }

  // 11. Topbar MetaMask wallet pill (silent check on load, click to connect)
  const walletPill = document.getElementById("wallet-pill");
  if (walletPill) {
    const chainLabel = (hexId) => {
      if (!hexId) return "";
      const id = parseInt(hexId, 16);
      if (id === 11155111) return "Sepolia";
      if (id === 1337 || id === 31337) return "Local";
      return `Chain ${id}`;
    };
    const renderWallet = (accounts, chainId) => {
      if (!accounts || !accounts.length) {
        walletPill.textContent = "Connect Wallet";
        walletPill.classList.remove("connected");
        return;
      }
      const a = accounts[0];
      const net = chainLabel(chainId);
      walletPill.textContent = `${a.slice(0, 6)}…${a.slice(-4)}${net ? " · " + net : ""}`;
      walletPill.classList.add("connected");
    };
    if (window.ethereum) {
      Promise.all([
        window.ethereum.request({ method: "eth_accounts" }).catch(() => []),
        window.ethereum.request({ method: "eth_chainId" }).catch(() => ""),
      ]).then(([accs, cid]) => renderWallet(accs, cid));
      window.ethereum.on?.("accountsChanged", (accs) => {
        window.ethereum.request({ method: "eth_chainId" }).then((cid) => renderWallet(accs, cid)).catch(() => renderWallet(accs, ""));
      });
      window.ethereum.on?.("chainChanged", (cid) => {
        window.ethereum.request({ method: "eth_accounts" }).then((accs) => renderWallet(accs, cid)).catch(() => {});
      });
      walletPill.addEventListener("click", async () => {
        try {
          const accs = await window.ethereum.request({ method: "eth_requestAccounts" });
          const cid = await window.ethereum.request({ method: "eth_chainId" }).catch(() => "");
          renderWallet(accs, cid);
        } catch (_err) {}
      });
    } else {
      walletPill.textContent = "No MetaMask";
    }
  }

  // 12. Copy-to-clipboard buttons
  document.querySelectorAll(".copy-btn[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const value = btn.dataset.copy || "";
      if (!value) return;
      try {
        await navigator.clipboard.writeText(value);
        const orig = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => { btn.textContent = orig; }, 1400);
      } catch (_err) {}
    });
  });

  // 13. Live table search & status filter pills
  const applyTableFilter = (tableId) => {
    const table = document.getElementById(tableId);
    if (!table) return;
    const input = document.querySelector(`[data-filter-table="${tableId}"]`);
    const activePill = document.querySelector(`[data-filter-group="${tableId}"] .filter-pill.active`);
    const q = (input ? input.value : "").trim().toLowerCase();
    const tag = activePill ? activePill.dataset.filterVal : "all";
    table.querySelectorAll("tbody tr").forEach((tr) => {
      const textMatch = !q || tr.textContent.toLowerCase().includes(q);
      const tags = (tr.dataset.tags || "").split(/\s+/);
      const tagMatch = tag === "all" || tags.includes(tag);
      tr.hidden = !(textMatch && tagMatch);
    });
  };
  document.querySelectorAll("[data-filter-table]").forEach((input) => {
    input.addEventListener("input", () => applyTableFilter(input.dataset.filterTable));
  });
  document.querySelectorAll("[data-filter-group]").forEach((group) => {
    const tableId = group.dataset.filterGroup;
    group.querySelectorAll(".filter-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        group.querySelectorAll(".filter-pill").forEach((p) => p.classList.toggle("active", p === pill));
        applyTableFilter(tableId);
      });
    });
  });
})();
