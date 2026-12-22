// Sends registrations and transfers through the user's own wallet. The server builds
// each transaction's data and checks the result, but never sees a private key.
(function () {
  const csrf = document.querySelector('meta[name="csrf-token"]').content;

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(body || {}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "The server couldn't complete that.");
    return data;
  }

  async function useChain(prepared) {
    const hexId = "0x" + prepared.chainId.toString(16);
    try {
      await ethereum.request({ method: "wallet_switchEthereumChain", params: [{ chainId: hexId }] });
    } catch (error) {
      if (error.code !== 4902) throw error; // 4902: the wallet doesn't know this chain yet.
      if (!prepared.rpcUrl) throw new Error(`Add the ${prepared.chainName} network to MetaMask, then try again.`);
      await ethereum.request({
        method: "wallet_addEthereumChain",
        params: [{
          chainId: hexId,
          chainName: prepared.chainName,
          rpcUrls: [prepared.rpcUrl],
          nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
        }],
      });
    }
  }

  async function send(from, prepared) {
    await useChain(prepared);
    const transaction = { method: "eth_sendTransaction", params: [{ from, to: prepared.to, data: prepared.data }] };
    try {
      return await ethereum.request(transaction);
    } catch (error) {
      // 4100: newer MetaMask grants a site permission per network, and the switch can
      // leave this network without it. Ask for permission again, then retry once.
      if (error.code !== 4100) throw error;
      await ethereum.request({ method: "wallet_requestPermissions", params: [{ eth_accounts: {} }] });
      const [account] = await ethereum.request({ method: "eth_requestAccounts" });
      if (account.toLowerCase() !== from.toLowerCase()) {
        throw new Error(`Select ${from} in MetaMask, then click the button again.`);
      }
      return ethereum.request(transaction);
    }
  }

  function message(error) {
    if (error.code === 4001) return "You cancelled in MetaMask, so nothing was sent.";
    if (error.code === 4100) {
      return "MetaMask hasn't allowed this site to use your account on this network. " +
        "Open MetaMask, connect this site for that network, then click the button again.";
    }
    if (error.code === -32002) return "MetaMask is already showing a request. Open MetaMask and answer it.";
    if (/insufficient funds/i.test(error.message || "")) {
      return "This account has no test ETH on this network. On Sepolia, get free test ETH " +
        "from a Sepolia faucet, then click the button again.";
    }
    return error.message || "Something went wrong.";
  }

  // Wraps a button's click handler with the wallet checks and error display.
  function walletButton(button, status, run) {
    button.addEventListener("click", async () => {
      if (!window.ethereum) {
        status.textContent = "MetaMask wasn't found. Install the browser extension, then reload this page.";
        return;
      }
      button.disabled = true;
      try {
        status.textContent = "Connect your wallet in MetaMask…";
        const [from] = await ethereum.request({ method: "eth_requestAccounts" });
        await run(from);
        location.reload();
      } catch (error) {
        status.textContent = message(error);
        button.disabled = false;
      }
    });
  }

  const register = document.getElementById("register");
  if (register) {
    const status = document.getElementById("register-status");
    const stepper = document.getElementById("reg-stepper");
    const setStep = (activeStep) => {
      if (!stepper) return;
      stepper.querySelectorAll(".reg-step").forEach((el) => {
        const n = Number(el.dataset.step);
        el.classList.toggle("done", n < activeStep);
        el.classList.toggle("active", n === activeStep);
      });
    };
    walletButton(register, status, async (from) => {
      const prepared = await post(register.dataset.prepare, { wallet: from });
      if (prepared.stage === "commit") {
        setStep(1);
        status.textContent = "Step 1 of 2: confirm the sealed commitment in MetaMask…";
        const commitTx = await send(from, prepared);
        setStep(2);
        status.textContent = "Step 1 of 2: waiting for the blockchain…";
        await post(register.dataset.commit, { tx_hash: commitTx });
      }
      setStep(3);
      const reveal = await post(register.dataset.reveal, { wallet: from });
      status.textContent = "Step 2 of 2: confirm the registration in MetaMask…";
      const revealTx = await send(from, reveal);
      status.textContent = "Step 2 of 2: waiting for the blockchain…";
      await post(register.dataset.confirm, { tx_hash: revealTx });
      setStep(4);
    });
  }

  const transfer = document.getElementById("transfer");
  if (transfer) {
    const status = document.getElementById("transfer-status");
    walletButton(transfer, status, async (from) => {
      const newOwner = document.getElementById("new-owner").value.trim();
      const prepared = await post(transfer.dataset.prepare, { new_owner: newOwner });
      status.textContent = "Confirm the transfer in MetaMask…";
      const txHash = await send(from, prepared);
      status.textContent = "Waiting for the blockchain…";
      await post(transfer.dataset.confirm, { tx_hash: txHash });
    });
  }
})();
