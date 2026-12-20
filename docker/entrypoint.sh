#!/bin/sh
# Register the Compose chain with Brownie, wait for it, then run the command.
set -e

brownie networks add Ethereum "$SWARMVISION_NETWORK" host="$SWARMVISION_CHAIN_URL" chainid=5777 >/dev/null 2>&1 || true

until python -c "import urllib.request, json, os; urllib.request.urlopen(urllib.request.Request(os.environ['SWARMVISION_CHAIN_URL'], data=json.dumps({'jsonrpc':'2.0','id':1,'method':'eth_blockNumber','params':[]}).encode(), headers={'Content-Type':'application/json'}), timeout=2)" 2>/dev/null; do
  echo "Waiting for the chain..."
  sleep 2
done

exec "$@"
