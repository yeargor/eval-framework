# Transition Table Source (v1)

| from_state | to_state | guard |
| --- | --- | --- |
| S0_DIAGNOSE | S1_GENERATE | true |
| S1_GENERATE | S2_EVALUATE | true |
| S2_EVALUATE | S3_SELECT | true |
| S3_SELECT | S4_PROMOTE_OR_ROLLBACK | true |
| S4_PROMOTE_OR_ROLLBACK | S6_FINAL | winner_exists |
| S4_PROMOTE_OR_ROLLBACK | S6_FINAL | !winner_exists |
| S0_DIAGNOSE | S6_FINAL | needs_direction_decision |
