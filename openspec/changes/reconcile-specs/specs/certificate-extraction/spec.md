## REMOVED Requirements

### Requirement: Extraction incorporates configured field label aliases
**Reason**: Duplicates field-label-mapping, which owns how aliases are scoped and consumed. Its "Unclassified document uses global aliases only" scenario also contradicted field-label-mapping "Pre-detected issuer uses scoped aliases before extraction", which matches the implemented behavior.
**Migration**: Refer to field-label-mapping "Aliases can be scoped globally or per entity" and "Extraction consumes active aliases" (which absorbs the label-example and evidence rules from this requirement); no behavior change.
