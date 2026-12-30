# PyZest platform boundary

Adapted from forge-ci/kernal-api at 364f2681ef34c9fd4e0add22b6fd6ed33d6409d5,
under the included BSD-3-Clause license. The pre-expansion scanner follows
inactive modules too. Only the private pyzest-platform library may select
the host. Record the concrete directories in ci.toml. Run the complete
check with `bash ci/lint.sh`. Remove corresponding entries from the two
migration inventories when moving code. Never extend the inventories.
