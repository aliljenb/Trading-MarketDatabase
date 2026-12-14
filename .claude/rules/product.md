# Product

A local Market Database that provides price data to internal trading apps and is in sync with the central `TradingItemStore`.
The Market Database subscribes to the `TradingItemStore` and is synced by a bot that can be triggered manually or by cron.
Price data is retrieved by the `tis-client`'s API, which also manage the subscription to the `TradingItemStore`.

## Vision

A trader can develop their own application and get price data locally from the Market Database without having to make
API calls to an external data provider.

## Problem

A trader might have multiple apps that would exhaust the quota to an external data provider if all apps were to call the external API. 

## Target users

A trader with multiple apps and the need for price data.

## Goals

The data from the Market Database shall be in sync with the `TradingItemStore` and be able to be trusted with correct data.
`TradingItemStore`'s external provider API shall not be exhausted.
The apps shall use the `tis-client` library to fetch price data from the `TradingItemStore` and to manage 
its subscription to the `TradingItemStore`.

## Non-goals

The Market Database shall NOT use any other external API than `TradingItemStore` to fetch price data.

## Success metrics

The Market Database syncs with the `TradingItemStore` efficiently, i.e. only transfer diffs from the `TradingItemStore` when possible.

## Glossary

The project's ubiquitous language lives in `docs/domain/glossary.md` —
add and define domain terms there, not here.
