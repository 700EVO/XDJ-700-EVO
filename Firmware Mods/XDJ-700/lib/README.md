# lib/

The one copy of the XDJ-700 mods' shared tools. Details: xdjtools/README.md.

```
lib/
  xdjtools/       the shared Python tools (SH-4 assembler + interpreter, image LZ, C64x+ patch kit, UPD packer, ...)
  bin/            C sources of lzss_enc and c6xdis_raw, and build.sh (no binaries are shipped)
  third_party/    the cdj-nxs2 C66x instruction decoder that c6xdis_raw links (GPL; see ../../../THIRD_PARTY/README.md)
  tests/          the self-tests (run.sh) and oracle/ (frozen copies of the tools as they were before they were merged)
```
