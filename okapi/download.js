// Replacement for /okapi/utils/download.js: fetch images directly instead of through
// IdleRPG's private proxy (which BottyRPG doesn't have). Mounted over the original by docker-compose.
const nodeFetch = require("node-fetch");

async function fetch(url) {
  const response = await nodeFetch(url, {
    timeout: 10 * 1000,
    size: 8000000,
    headers: { "User-Agent": "Mozilla/5.0 (BottyRPG Okapi)" },
  });
  if (!response.ok) {
    throw new Error(`download failed: HTTP ${response.status} for ${url}`);
  }
  return response;
}

async function getData(url) {
  const response = await fetch(url);
  return await response.buffer();
}

async function getDataPipe(url) {
  const response = await fetch(url);
  return response.body;
}

module.exports = { getData: getData, getDataPipe: getDataPipe };
