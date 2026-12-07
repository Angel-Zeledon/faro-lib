"""Writes the accounting contract fixtures. Run once; the JSON files are what the tests read.

Every fixture has `_source` (the documentation it follows) and `_provenance` (what
in it is the documentation's own example, and what we derived from the documented
schema to exercise an edge case). Nothing here was captured from a live company.

Xero: the examples are copied from Xero's official OpenAPI description
(github.com/XeroAPI/Xero-OpenAPI, `xero_accounting.yaml` and `xero-identity.yaml`,
version 21.0.0), which is the machine-readable form of developer.xero.com's API
reference and what Xero's own SDKs are generated from.

QuickBooks Online: Intuit's API reference (developer.intuit.com) renders in the
browser and refused automated reads when these were written, so the shapes follow
the documented field names (QueryResponse wrapper, Item / Vendor / CompanyInfo
entities, Fault envelope, OAuth 2.0 token response) as recalled from the
reference, NOT a captured or re-read payload. The first real connection is the
verification.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent

XERO_ACCOUNTING_SPEC = "https://github.com/XeroAPI/Xero-OpenAPI/blob/master/xero_accounting.yaml"
XERO_IDENTITY_SPEC = "https://github.com/XeroAPI/Xero-OpenAPI/blob/master/xero-identity.yaml"
XERO_ITEMS_DOC = "https://developer.xero.com/documentation/api/accounting/items"
XERO_CONTACTS_DOC = "https://developer.xero.com/documentation/api/accounting/contacts"
XERO_OAUTH_DOC = "https://developer.xero.com/documentation/guides/oauth2/auth-flow"
QBO_ITEM_DOC = "https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/item"
QBO_VENDOR_DOC = "https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/vendor"
QBO_COMPANY_DOC = "https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/companyinfo"
QBO_QUERY_DOC = "https://developer.intuit.com/app/developer/qbo/docs/learn/explore-the-quickbooks-online-api/data-queries"
QBO_OAUTH_DOC = "https://developer.intuit.com/app/developer/qbo/docs/develop/authentication-and-authorization/oauth-2.0"
QBO_ERRORS_DOC = "https://developer.intuit.com/app/developer/qbo/docs/develop/troubleshooting/error-codes"

QBO_NOT_FETCHED = ("Intuit's reference renders in the browser and refused automated reads when this fixture was "
                   "written: the shape follows the documented field names recalled from the reference, NOT a "
                   "captured or re-read payload. The first real connection is the verification.")


def write(name, source, provenance, body, **extra):
    doc = {"_source": source, "_provenance": provenance, **extra, "body": body}
    (HERE / name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ── Xero ─────────────────────────────────────────────────────────────────────
XERO_ITEMS_EXAMPLE = {
    "Id": "8487e8d7-5fb3-4f02-b949-dec8f1e38182", "Status": "OK", "ProviderName": "Provider Name Example",
    "DateTimeUTC": "/Date(1552331874897)/",
    "Items": [
        {"ItemID": "c8c54d65-f3f2-452d-926e-bf450b12fb07", "Code": "123", "Description": "Guitars Fender Strat",
         "UpdatedDateUTC": "/Date(1551981476267+0000)/", "PurchaseDetails": {},
         "SalesDetails": {"UnitPrice": 5000.0000, "AccountCode": "200", "TaxType": "OUTPUT2"},
         "Name": "Guitars", "IsTrackedAsInventory": False, "IsSold": True, "IsPurchased": False},
        {"ItemID": "a4544d51-48f6-441f-a623-99ecbced6ab7", "Code": "abc65591", "Description": "Barfoo",
         "UpdatedDateUTC": "/Date(1552331873580+0000)/", "PurchaseDetails": {}, "SalesDetails": {},
         "Name": "Hello11350", "IsTrackedAsInventory": False, "IsSold": True, "IsPurchased": True},
        {"ItemID": "5a70a272-a481-4bcf-a8ca-efffd923ab48", "Code": "fg78Ac",
         "Description": "Fender Stratocaster Sunburst", "PurchaseDescription": "Fender Stratocaster Sunburst",
         "UpdatedDateUTC": "/Date(1552331874000+0000)/",
         "PurchaseDetails": {"UnitPrice": 1500.0000, "COGSAccountCode": "500", "TaxType": ""},
         "SalesDetails": {"UnitPrice": 5000.0000, "AccountCode": "200", "TaxType": "OUTPUT2"},
         "Name": "Fender Stratocaster", "IsTrackedAsInventory": True, "InventoryAssetAccountCode": "140",
         "TotalCostPool": 0.00, "QuantityOnHand": 0.0000, "QuantityAvailable": 0.0000,
         "QuantityOnBackOrder": 0.0000, "IsSold": True, "IsPurchased": True},
    ],
}
write("xero_items.json", XERO_ITEMS_DOC,
      "Verbatim: the 200 example of GET /Items (operationId getItems) in Xero's OpenAPI description "
      f"({XERO_ACCOUNTING_SPEC}). Two untracked items and one tracked item with QuantityOnHand 0 and "
      "PurchaseDetails.UnitPrice 1500.",
      XERO_ITEMS_EXAMPLE)

write("xero_items_stocked.json", XERO_ITEMS_DOC,
      "Derived from the documented Item schema (Code, Name, IsTrackedAsInventory, QuantityOnHand, "
      "PurchaseDetails.UnitPrice) to exercise stock with quantities, a negative quantity, a tracked item with "
      "no purchase price and a duplicated code. The first entry is the documentation's own tracked example "
      "with a quantity set.",
      {"Id": "derived", "Status": "OK", "Items": [
          {**XERO_ITEMS_EXAMPLE["Items"][2], "QuantityOnHand": 12.0000},
          {"ItemID": "00000000-0000-0000-0000-000000000002", "Code": "STR-09", "Name": "Strings 09 gauge",
           "IsTrackedAsInventory": True, "QuantityOnHand": 140.0000, "PurchaseDetails": {"UnitPrice": 3.2500}},
          {"ItemID": "00000000-0000-0000-0000-000000000003", "Code": "AMP-01", "Name": "Amplifier",
           "IsTrackedAsInventory": True, "QuantityOnHand": -2.0000, "PurchaseDetails": {"UnitPrice": 220.0}},
          {"ItemID": "00000000-0000-0000-0000-000000000004", "Code": "PICK-1", "Name": "Picks (bag)",
           "IsTrackedAsInventory": True, "QuantityOnHand": 30.0000, "PurchaseDetails": {}},
          {"ItemID": "00000000-0000-0000-0000-000000000005", "Code": "str-09", "Name": "Strings duplicate",
           "IsTrackedAsInventory": True, "QuantityOnHand": 1.0000, "PurchaseDetails": {"UnitPrice": 3.0}},
          XERO_ITEMS_EXAMPLE["Items"][0],
      ]})


def xero_contact(cid, name, supplier, email="", status="ACTIVE"):
    return {"ContactID": cid, "ContactStatus": status, "Name": name, "EmailAddress": email,
            "Phones": [{"PhoneType": "DEFAULT", "PhoneNumber": "847-1294", "PhoneAreaCode": "(626)",
                        "PhoneCountryCode": ""}],
            "IsSupplier": supplier, "IsCustomer": not supplier}


write("xero_contacts.json", XERO_CONTACTS_DOC,
      "Verbatim in the fields the connector reads (ContactID, ContactStatus, Name, EmailAddress, Phones, "
      "IsSupplier, IsCustomer, pagination): the 200 example of GET /Contacts (operationId getContacts) in "
      f"Xero's OpenAPI description ({XERO_ACCOUNTING_SPEC}); addresses, balances and the other fields the "
      "connector ignores are left out. Katherine Warren is a supplier, Lisa Parker is not.",
      {"Id": "04e93d48-e72f-4775-b7dd-15a041fab972", "Status": "OK", "ProviderName": "Xero API Partner",
       "DateTimeUTC": "/Date(1551399323399)/",
       "pagination": {"page": 1, "pageSize": 100, "pageCount": 1, "itemCount": 2},
       "Contacts": [
           {"ContactID": "5cc8cf28-567e-4d43-b287-687cfcaec47c", "ContactStatus": "ACTIVE", "Name": "Katherine Warren",
            "FirstName": "Katherine", "LastName": "Warren", "EmailAddress": "kat.warren@clampett.com",
            "Phones": [{"PhoneType": "DDI", "PhoneNumber": "", "PhoneAreaCode": "", "PhoneCountryCode": ""},
                       {"PhoneType": "DEFAULT", "PhoneNumber": "847-1294", "PhoneAreaCode": "(626)",
                        "PhoneCountryCode": ""}],
            "IsSupplier": True, "IsCustomer": True},
           {"ContactID": "3ec601ad-eddc-4ccb-a8ac-736e88293b1b", "ContactStatus": "ACTIVE", "Name": "Lisa Parker",
            "FirstName": "Lisa", "LastName": "Parker", "EmailAddress": "lparker@parkerandco.com",
            "Phones": [{"PhoneType": "DEFAULT", "PhoneNumber": "266-3583", "PhoneAreaCode": "(510)",
                        "PhoneCountryCode": ""}],
            "IsSupplier": False, "IsCustomer": False}]})

write("xero_contacts_page1.json", XERO_CONTACTS_DOC,
      "Derived: page 1 of 2 of the documented `page` / `pagination` (page, pageSize, pageCount, itemCount) walk.",
      {"Status": "OK", "pagination": {"page": 1, "pageSize": 2, "pageCount": 2, "itemCount": 3},
       "Contacts": [xero_contact("00000000-0000-0000-0000-0000000000a1", "Andina Supplies", True, "ventas@andina.example"),
                    xero_contact("00000000-0000-0000-0000-0000000000a2", "Retail Customer", False)]})

write("xero_contacts_page2.json", XERO_CONTACTS_DOC,
      "Derived: page 2 of 2 of the same walk; its supplier is archived-looking but ACTIVE.",
      {"Status": "OK", "pagination": {"page": 2, "pageSize": 2, "pageCount": 2, "itemCount": 3},
       "Contacts": [xero_contact("00000000-0000-0000-0000-0000000000a3", "Pacific Imports", True)]})

write("xero_connections.json", XERO_OAUTH_DOC,
      f"Verbatim: the 200 example of GET /Connections in Xero's identity OpenAPI ({XERO_IDENTITY_SPEC}).",
      [{"id": "7cb59f93-2964-421d-bb5e-a0f7a4572a44", "tenantId": "fe79f7dd-b6d4-4a92-ba7b-538af6289c58",
        "tenantName": "Demo Company (NZ)", "tenantType": "ORGANISATION",
        "createdDateUtc": "2019-12-07T18:46:19.5165400", "updatedDateUtc": "2019-12-07T18:46:19.5187840"}])

write("xero_connections_two.json", XERO_OAUTH_DOC,
      "Derived: the documented example plus a second organisation and a PRACTICE tenant, as when a person "
      "authorises several organisations at once.",
      [{"id": "7cb59f93-2964-421d-bb5e-a0f7a4572a44", "tenantId": "fe79f7dd-b6d4-4a92-ba7b-538af6289c58",
        "tenantName": "Demo Company (NZ)", "tenantType": "ORGANISATION"},
       {"id": "11111111-2964-421d-bb5e-a0f7a4572a44", "tenantId": "22222222-b6d4-4a92-ba7b-538af6289c58",
        "tenantName": "Second Org Ltd", "tenantType": "ORGANISATION"},
       {"id": "33333333-2964-421d-bb5e-a0f7a4572a44", "tenantId": "44444444-b6d4-4a92-ba7b-538af6289c58",
        "tenantName": "An Accounting Practice", "tenantType": "PRACTICE"}])

write("xero_organisation.json", XERO_ACCOUNTING_SPEC,
      "Verbatim in the fields the connector reads (Name, BaseCurrency, CountryCode, OrganisationID): the 200 "
      "example of GET /Organisation (operationId getOrganisations).",
      {"Id": "27b7a645-a3ee-43c8-b2c6-a2fa7b84c8c5", "Status": "OK", "Organisations": [
          {"Name": "Dev Evangelist - Sid Test 3 (NZ-2016-02)", "BaseCurrency": "NZD", "CountryCode": "NZ",
           "OrganisationStatus": "ACTIVE", "OrganisationID": "b2c885a9-4bb9-4a00-9b6e-6c2bf60b1a2b"}]})

write("xero_token.json", XERO_OAUTH_DOC,
      "The token response fields (id_token, access_token, expires_in 1800, token_type 'Bearer', refresh_token, "
      "scope) follow the AccessToken schema of Xero's identity OpenAPI and the auth-flow guide; the values are "
      "invented.",
      {"id_token": "xero-id-token", "access_token": "xero-access-new", "expires_in": 1800,
       "token_type": "Bearer", "refresh_token": "xero-refresh-new",
       "scope": "offline_access accounting.settings.read accounting.contacts.read"})


# ── QuickBooks Online ────────────────────────────────────────────────────────
def qbo_item(iid, name, sku, qty, cost, vendor=None, typ="Inventory", track=True):
    item = {"Id": iid, "Name": name, "FullyQualifiedName": name, "Type": typ, "Active": True,
            "TrackQtyOnHand": track, "UnitPrice": 0, "Taxable": False, "sparse": False, "domain": "QBO",
            "SyncToken": "0", "InvStartDate": "2015-01-01",
            "IncomeAccountRef": {"value": "79", "name": "Sales of Product Income"},
            "ExpenseAccountRef": {"value": "80", "name": "Cost of Goods Sold"},
            "AssetAccountRef": {"value": "81", "name": "Inventory Asset"},
            "MetaData": {"CreateTime": "2015-12-09T11:12:39-08:00", "LastUpdatedTime": "2015-12-09T11:12:41-08:00"}}
    if sku is not None:
        item["Sku"] = sku
    if qty is not None:
        item["QtyOnHand"] = qty
    if cost is not None:
        item["PurchaseCost"] = cost
    if vendor:
        item["PrefVendorRef"] = {"value": vendor[0], "name": vendor[1]}
    return item


write("qbo_items_page1.json", QBO_ITEM_DOC,
      "The 'Garden Supplies' inventory item (Id 19, TrackQtyOnHand true, QtyOnHand 10, InvStartDate, the three "
      "account refs, MetaData) follows the reference's create-item example. Sku, PurchaseCost, PrefVendorRef, "
      "the SKU-less item, the negative quantity and the QueryResponse paging fields (startPosition, maxResults) "
      f"are derived from the documented schema. {QBO_NOT_FETCHED}",
      {"QueryResponse": {"Item": [
          qbo_item("19", "Garden Supplies", "GS-100", 10, 4.5, ("56", "Bob's Burger Joint")),
          qbo_item("20", "Pump", "PMP-1", 25, 10.0, ("30", "Books by Bessie")),
          qbo_item("23", "Sprinkler Heads", "SH-1", 40, 0),
       ], "startPosition": 1, "maxResults": 3}, "time": "2015-12-09T11:12:39.748-08:00"},
      qbo_not_fetched=True)

write("qbo_items_page2.json", QBO_ITEM_DOC,
      f"Derived: the second (last, short) page of STARTPOSITION/MAXRESULTS paging. {QBO_NOT_FETCHED}",
      {"QueryResponse": {"Item": [
          qbo_item("21", "Rock Fountain", None, 2, 125.0),
          qbo_item("22", "Sprinkler Pipes", "SP-3", -4, 2.75),
       ], "startPosition": 4, "maxResults": 2}, "time": "2015-12-09T11:12:40.100-08:00"},
      qbo_not_fetched=True)

write("qbo_items_empty.json", QBO_QUERY_DOC,
      f"Derived: a query past the last row answers an empty QueryResponse object. {QBO_NOT_FETCHED}",
      {"QueryResponse": {}, "time": "2015-12-09T11:12:41.000-08:00"}, qbo_not_fetched=True)

write("qbo_vendors.json", QBO_VENDOR_DOC,
      "Vendor 'Books by Bessie' (Id 30: DisplayName, CompanyName, PrimaryEmailAddr, PrimaryPhone) and "
      "'Bob's Burger Joint' (Id 56) follow the sandbox company the reference's examples use. The vendor with "
      f"only a CompanyName is derived. {QBO_NOT_FETCHED}",
      {"QueryResponse": {"Vendor": [
          {"Id": "30", "DisplayName": "Books by Bessie", "CompanyName": "Books by Bessie", "Active": True,
           "PrimaryEmailAddr": {"Address": "Books@Intuit.com"}, "PrimaryPhone": {"FreeFormNumber": "(650) 555-7745"},
           "Vendor1099": False, "Balance": 0, "SyncToken": "0"},
          {"Id": "56", "DisplayName": "Bob's Burger Joint", "Active": True, "Vendor1099": False, "Balance": 0,
           "SyncToken": "0"},
          {"Id": "57", "CompanyName": "Hall Properties", "Active": True, "SyncToken": "0"},
       ], "startPosition": 1, "maxResults": 3}, "time": "2015-12-09T11:12:42.000-08:00"},
      qbo_not_fetched=True)

write("qbo_companyinfo.json", QBO_COMPANY_DOC,
      f"The CompanyInfo read response (CompanyName, Country, Id = the realmId). {QBO_NOT_FETCHED}",
      {"CompanyInfo": {"CompanyName": "Sandbox Company_US_1", "LegalName": "Sandbox Company_US_1",
                       "Country": "US", "Id": "1", "SyncToken": "4"},
       "time": "2015-12-09T11:12:43.000-08:00"}, qbo_not_fetched=True)

write("qbo_count.json", QBO_QUERY_DOC,
      f"A `select count(*)` query answers QueryResponse.totalCount. {QBO_NOT_FETCHED}",
      {"QueryResponse": {"totalCount": 5}, "time": "2015-12-09T11:12:44.000-08:00"}, qbo_not_fetched=True)

write("qbo_fault_401.json", QBO_ERRORS_DOC,
      "The authentication fault envelope (Fault.Error[].Message/Detail/code '3200', type "
      f"'AuthenticationFault') that answers an invalid or expired access token. {QBO_NOT_FETCHED}",
      {"Fault": {"Error": [{"Message": "message=AuthenticationFailed; errorCode=003200; statusCode=401",
                            "Detail": "Token expired", "code": "3200"}], "type": "AuthenticationFault"},
       "time": "2015-12-09T11:12:45.000-08:00"}, qbo_not_fetched=True)

write("qbo_fault_query.json", QBO_ERRORS_DOC,
      f"A query parser fault (code 4000, type 'ValidationFault') answering 400. {QBO_NOT_FETCHED}",
      {"Fault": {"Error": [{"Message": "Error parsing query", "Detail": "QueryParserError: Encountered ...",
                            "code": "4000"}], "type": "ValidationFault"},
       "time": "2015-12-09T11:12:46.000-08:00"}, qbo_not_fetched=True)

write("qbo_token.json", QBO_OAUTH_DOC,
      "The bearer token response fields (token_type, expires_in 3600, refresh_token, "
      "x_refresh_token_expires_in, access_token) follow the OAuth 2.0 guide; the values are invented. "
      f"{QBO_NOT_FETCHED}",
      {"token_type": "bearer", "expires_in": 3600, "refresh_token": "AB11-qbo-refresh-new",
       "x_refresh_token_expires_in": 8726400, "access_token": "eyJ-qbo-access-new"},
      qbo_not_fetched=True)
