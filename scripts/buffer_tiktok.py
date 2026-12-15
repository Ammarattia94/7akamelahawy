"""Shared TikTok delivery for 7akawy Ammar. Default invocation only checks access."""
import json
import os
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def request(url, data, headers):
    req = Request(url, data=data, headers={**headers, "Authorization": "Bearer " + os.environ["BUFFER_API_KEY"]})
    try:
        with urlopen(req, timeout=90) as response:
            limits = response.headers.get_all("RateLimit", [])
            remaining = [int(n) for policy in limits for n in re.findall(r"\br=(\d+)", policy)]
            if remaining:
                print("Smallest remaining request allowance:", min(remaining))
                if min(remaining) < 5:
                    raise RuntimeError("Low quota. Pause until reset.")
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Buffer HTTP {exc.code}") from None


def graphql(query):
    result = request("https://api.buffer.com", json.dumps({"query": query}).encode(),
                     {"Content-Type": "application/json"})
    if result.get("errors"):
        for error in result["errors"]:
            print("Buffer:", error["message"][:180].replace(os.environ["BUFFER_API_KEY"], "[redacted]"))
        raise RuntimeError("Buffer API check failed")
    return result["data"]


def connection():
    orgs = graphql("{ account { organizations { id } } }")["account"]["organizations"]
    if len(orgs) != 1:
        raise RuntimeError("Expected one Buffer organization")
    org = orgs[0]["id"]
    query = """{ channels(input: {organizationId: %s, filter: {isLocked: false}}) {
        id name service externalLink isQueuePaused
    } }""" % json.dumps(org)
    channels = graphql(query)["channels"]
    matches = [c for c in channels if c["service"].lower() == "tiktok" and
               (c["name"].lower().lstrip("@") == "toonammar" or
                (c.get("externalLink") or "").lower().rstrip("/").endswith("/@toonammar"))]
    if len(matches) != 1:
        raise RuntimeError(f"Expected @toonammar, found {len(matches)} matches among {len(channels)} channels")
    if matches[0]["isQueuePaused"]:
        raise RuntimeError("TikTok queue paused")
    print("Verified active TikTok channel @toonammar")
    return org, matches[0]["id"]


if __name__ == "__main__":
    connection()
