---
title: Health Product Shortages Canada — Public API Access
source_url: https://healthproductshortages.ca/blog/52
publisher: Health Product Shortages Canada
retrieved: '2026-12-06'
note: Retrieved with a hosted web-scraping service because the site serves a bot challenge to automated clients; content transcribed as published (post dated 2026-04-15).
---

# Public API Access

The website now provides public access to the health product shortage and discontinuation report database through an Application Programming Interface (API). The API allows developers to access that information through a standard REST web API by returning JSON content for use in their own applications.

## Access settings

| Setting | Value |
|---|---|
| Base URL | https://healthproductshortages.ca/api/v1 |
| Content-type | application/json |
| Parameter encoding | application/x-www-form-urlencoded |
| Authorization header | auth-token |

## Response formats

An invalid request will include an error object containing English and French explanations, for example `{"error": {"en": "", "fr": ""}}`.

A list response, like the search query, returns paginated data with: total (objects matched), limit (maximum objects returned in a single request), offset (starting index, default 0), page (current page according to limit and offset), remaining (objects available after the current page), data (array of the requested data) and total_pages.

Requests returning a single object provide a standard JSON object.

## Rate limiting

For availability reasons, each account is rate limited to a maximum of 1000 requests per hour. Requests above that rate return a 429 response code. Higher rates can be requested through the contact form.

## Endpoints

Authentication requires a valid web account, which in turn requires a verified email. Each subsequent request requires the authorization header.

### Login

POST `login` with parameters email and password (no authorization header). Response codes: 200 request OK; 400 bad request (check email/password); 403 account not verified. A valid request returns the logged-in user data; the user token is returned in the auth-token header, with expiry information in the expiry-date key.

### Report search

GET `search` with the auth-token header. Parameters: orderby (id, company_name, brand_name, status, type, updated_date), order (asc or desc), filter_status (resolved, anticipated_shortage, active_confirmed, avoided_shortage, discontinued), term (main text search value), din, report_id. Response codes: 200 OK; 400 invalid parameters; 403 invalid user token. Returns shortage and discontinuation reports as a list response. For extracting multiple reports, sorting by report ID in ascending order (orderby id, order asc) is required.

### Single shortage report

GET `shortages/{shortage report ID}`: returns a more detailed snapshot of one shortage report. Response codes: 200 OK; 403 invalid user token; 400 report unavailable; 404 not found.

### Single discontinuation report

GET `discontinuances/{discontinuation report ID}`: returns a more detailed snapshot of one discontinuation report, with the same response codes.
