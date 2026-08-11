delpaths(
  # Remove examples object
  [["examples"]] + 
  # Remove the top-level objects in anyOf except Request and Response
  [path(.anyOf[] | select(.properties | keys[0] | IN("Request", "Response") | not)) ] +
  # Remove the type definitions in $defs except the one used by ACAL UML's PDP_API package (cf. ACAL Core spec - Annex G)
  [path(.["$defs"][])|select(.[1] | IN("URI", "Name", "VersionType", "IdentifierType", "LocalIdentifierType", "DecisionType", "MediaType", "ContentEncodingType", "AnyType", "IdReferenceType", "ExactMatchIdReferenceType", "PrimitiveValueType", "TypedValueType","ValueType", "StructuredValueTypeTree", "StructuredValueTypeExtensionsDisabled", "NoticeType", "AttributeType", "AttributeAssignmentType", "ResultEntityType", "RequestDefaultsTypeTree", "RequestDefaultsTypeExtensionsDisabled", "RequestType", "RequestEntityType", "ContentType", "RequestAttributeType", "ResponseType", "ResultType", "MultiRequestsType", "RequestReferenceType", "StatusType", "StatusCodeType", "StatusDetailType", "MissingAttributeDetailType") | not)]
)