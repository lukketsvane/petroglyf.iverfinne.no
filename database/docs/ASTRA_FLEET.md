# Astra reconstruction fleet

The fleet runs on CYGNUS using the existing AWS CLI profile `agent-toolkit`, account 805496480827, region `us-east-1` and model ID `us.openai.gpt-6.2-astra`. No new AWS infrastructure or credentials are created.

## Run

From the repository root, refresh `data/astra-fleet/figma-claims.json` from the live Figma review boards before preparing or running. The file is an array of source IDs and board IDs.

~~~powershell
python scripts/astra_fleet.py prepare --limit 10
python scripts/astra_fleet.py status
python scripts/test_astra_fleet.py -v
python scripts/astra_fleet.py run --workers 10
~~~

Each worker reviews one archived source and proposes groups from numbered source-ink components. Python validates the response and reconstructs only selected original source pixels. Model proposals are not archaeological identifications. Native coordinates, source hash, provenance, omissions, uncertain groups, and mask QA are retained. Outputs require independent visual review and verified Figma transfer; they contribute zero to the milestone until accepted.

## Pilot and continuation

The initial pilot is limited to ten requests after a successful account and live-model smoke test, with a maximum of 3072 output tokens per worker request. An exclusive local marker prevents a second pilot. It must not be reset without verifying actual costs and an approved further budget. The Petroglyf reconstruction hourly task alone owns pilot execution; the Nordic scene reconstruction task avoids active fleet jobs. Both continue ordinary reconstruction when AWS is unavailable.

On 2026-12-01, ten source jobs with 937 detected ink components were prepared. These are not 937 verified motifs. Four local unit tests passed, including a mocked worker/materialization test, the account-block gate, proposal validation, and the single-use ten-call limit. The real AWS invocation was denied pending AWS account verification despite the configured model authorization. No live Astra worker batch was executed. The hourly coordinator will check access again; actual inference remains unverified until AWS accepts a request.
