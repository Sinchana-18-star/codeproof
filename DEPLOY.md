# Deploying CodeProof publicly

This puts the website on the internet (Render, free plan) and the smart contract on
Ethereum's **Sepolia** test network. Sepolia ETH is free test money, so nothing here
costs anything.

You need accounts on **GitHub**, **Render** and **Alchemy** (or Infura), and the
**MetaMask** extension. Follow the steps in order. Run the commands in PowerShell, in
the `CodeProof` folder.

## 1. Get a Sepolia connection (Alchemy)

1. Sign up at alchemy.com and create an app on **Ethereum › Sepolia**.
2. Copy its **HTTPS** URL. It looks like `https://eth-sepolia.g.alchemy.com/v2/…`.

That URL contains your API key. Treat it like a password: never commit it or post it.

## 2. Make a deploying wallet with test ETH

1. In MetaMask, choose **Add account › Create a new account** and name it "CodeProof
   deployer". Use this account for deploying and nothing else.
2. Switch MetaMask to the **Sepolia** network (show test networks in MetaMask settings
   if you don't see it).
3. Get free Sepolia ETH for this account from a Sepolia faucet. Search "Sepolia faucet";
   Google Cloud and Alchemy both run one. About 0.05 ETH is plenty.

## 3. Deploy the contract to Sepolia

In MetaMask, open the deployer account's **Account details › Show private key** and copy
it. Then, in PowerShell:

```bash
$env:CODEPROOF_RPC_URL = "PASTE-YOUR-ALCHEMY-URL"
```

```bash
$env:CODEPROOF_DEPLOYER_KEY = "PASTE-THE-DEPLOYER-PRIVATE-KEY"
```

```bash
$env:CODEPROOF_DEPLOYMENT = "deployments\sepolia.json"
```

```bash
& "$env:USERPROFILE\.venvs\codeproof\Scripts\python.exe" -m codeproof.deploy
```

It prints `CodeProofRegistry deployed at 0x…` after about a minute, and writes
`deployments\sepolia.json` (the contract's public address and interface, with no secrets).
Then remove the key from the window straight away:

```bash
Remove-Item Env:CODEPROOF_DEPLOYER_KEY
```

The key is only ever read from that variable on your computer. It is never saved to a
file or sent to the website.

## 4. Put the code on GitHub

1. On github.com, create a new **empty** repository named `codeproof` (no README).
2. Then run, using your repository's URL:

```bash
git remote add origin https://github.com/YOUR-NAME/codeproof.git
```

```bash
git add deployments/sepolia.json
```

```bash
git commit -m "Add Sepolia deployment"
```

```bash
git push -u origin main
```

`.gitignore` keeps your local database, secret key, chain data, slides and video out of
the repository.

## 5. Create the website on Render

1. On render.com, choose **New › Blueprint** and pick your `codeproof` repository.
   Render reads `render.yaml`.
2. When it asks, fill in:
   - `CODEPROOF_RPC_URL`: your Alchemy URL from step 1.
   - `CODEPROOF_PUBLIC_URL`: leave as `https://codeproof.onrender.com` for now.
3. Click **Apply** and wait for the build (a few minutes).
4. Render shows your site's address, for example `https://codeproof-ab12.onrender.com`.
   Put that exact address in `CODEPROOF_PUBLIC_URL` (**Environment** tab) and save.
   Render redeploys by itself.

## 6. Use it

Open your Render address. To register a project, MetaMask must be on **Sepolia**, and
the account needs a little Sepolia ETH from a faucet (each registration costs a tiny
amount of test ETH). The two MetaMask confirmations each take about 12 seconds on
Sepolia, instead of being instant as on Ganache.

Anyone can check a registration on **Sepolia Etherscan** too: search for the contract
address in `deployments/sepolia.json`.

## What's different from running it locally

- **The free plan sleeps** after 15 minutes without visitors. The first visit after that
  takes about a minute to wake it. Open the site a few minutes before presenting.
- **The website's database is reset** whenever the service restarts or redeploys, so
  accounts and reports disappear. Registrations are on Sepolia and stay forever: the
  Explorer and Verify pages keep showing them. A paid Render disk keeps the database
  (set `CODEPROOF_DATABASE` to a path on it).
- **The AI check is off.** The model needs more memory than the free plan has. Every
  other check works the same.
- **No automatic test ETH.** Locally, CodeProof gives new wallets test ETH; on Sepolia,
  people use a faucet.

## Running locally still works as before

Without these variables, CodeProof uses Ganache on your computer, exactly as in the
README.
