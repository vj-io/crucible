#!/bin/bash
# Oracle solution: apply the reference patch to the checkout in /app.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
