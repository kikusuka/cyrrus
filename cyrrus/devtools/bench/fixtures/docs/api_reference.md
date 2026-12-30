# Northlight API Reference

## Authentication
All requests require a bearer token in the Authorization header:
`Authorization: Bearer <token>`. Tokens are issued by the identity
service and expire after 24 hours.

## Rate limits
The API allows 100 requests per minute per token. Exceeding the limit
returns HTTP 429 with a Retry-After header.

## Pagination
List endpoints use cursor-based pagination. Pass the `cursor` value
from the previous response to fetch the next page; there is no offset
parameter.

## Errors
Errors return a JSON body with `code` and `message` fields. Client
errors are 4xx; server errors are 5xx.
