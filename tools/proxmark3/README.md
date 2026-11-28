# Proxmark3 client patches

Made against RRG/Iceman `0bf02faa4` (2026-11-16). Apply in this order and rebuild:

```
cd ~/proxmark3
git apply /path/to/OpenCylinder/tools/proxmark3/createdelegateapp-grant-mode.patch
git apply /path/to/OpenCylinder/tools/proxmark3/deleteapp-appauth.patch
make -j client
```

## `deleteapp --appauth` (used by the manager)

`deleteapp-appauth.patch` adds `--appauth` to `hf mfdes deleteapp`: it
authenticates with the **application's** master key (key 0 of the application
being deleted) instead of the card master key. That is how an organisation
removes **only its own** application from a shared card that it does not hold
the card master key of. The manager's card station uses it for "Remove
application". Verified on a DESFire EV3 (2026-11-28). The card allowed the
deletion with the application's own key and refused it for applications of
other organisations. Without `--appauth` the command behaves exactly as before.

## `createdelegateapp` grant mode (DAM, examples only)

`createdelegateapp-grant-mode.patch` adds two options to the Iceman/RRG
client's `hf mfdes createdelegateapp`:

- `--enck <32 bytes hex>` — the card owner's precomputed EncK
- `--dammac <8 bytes hex>` — the card owner's precomputed DAMMAC

With both given, the client sends those values instead of computing them, so
a **site** can create its delegated application with only the owner's grant
and the DAM auth key — it never needs the owner's DAM ENC/MAC keys
([`spec/card-format.md`](../../spec/card-format.md), "DAM in practice").
Without them the command behaves exactly as before.

Used by `examples/hospital/write_test_card.py --dam SLOT --grant FILE`;
verified on a DESFire EV3 (2026-11-27).
