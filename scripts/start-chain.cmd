@echo off
rem Starts the local blockchain. Keep this window open. Its data stays in instance\chain.
cd /d "%~dp0.."
if not exist instance\chain mkdir instance\chain
npx --yes ganache@7.9.2 --wallet.deterministic --chain.chainId 1337 --database.dbPath instance\chain
