<?xml version="1.0" encoding="UTF-8"?>
<!-- PDP API XML schema extraction (from full XACML XSD) XSL Sheet -->
<!-- Tested with Saxon XSLT processor. -->
<xsl:stylesheet version="3.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform" xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xsl:output encoding="UTF-8" indent="yes" method="xml"/>
  
  <!-- This element removes indentation with Xalan 2.7.1 (indentation preserved with Saxon 9.6.0.4). -->
  <xsl:strip-space elements="*" />
  
  <xsl:variable name="preservedGlobalElementNames" as="xs:string*" static="yes" select="('Request', 'ShortIdSetReference', 'RequestDefaults', 'RequestEntity', 'Content', 'Body', 'RequestAttribute', 'Value', 'MultiRequests', 'RequestReference', 'RequestEntityReference', 'Response', 'Result',  'Status', 'StatusCode', 'StatusMessage', 'StatusDetail', 'MissingAttributeDetail', 'ResultEntity', 'Attribute', 'Notice', 'AttributeAssignment', 'ApplicablePolicyReference', 'Expression', 'Argument')"/>
  <xsl:variable name="preservedGlobalComplexTypeNames" as="xs:string*" static="yes" select="('RequestType', 'RequestDefaultsType', 'RequestEntityType', 'ContentType', 'RequestAttributeType', 'ValueType', 'MultiRequestsType', 'RequestReferenceType', 'ResponseType', 'ResultType',  'StatusType', 'StatusCodeType', 'StatusDetailType', 'MissingAttributeDetailType', 'ResultEntityType', 'BaseAttributeType', 'AttributeType', 'NoticeType', 'AttributeAssignmentType', 'ExactMatchIdReferenceType', 'IdReferenceType', 'ExpressionType', 'ArgumentType')"/>
  <xsl:variable name="preservedGlobalSimpleTypeNames" as="xs:string*" static="yes" select="('IdentifierType', 'LocalIdentifierType', 'MediaType', 'ContentEncodingType', 'DecisionType', 'VersionType')"/>
  
  <!-- copy all except comment() / processing-instruction() -->
  <xsl:template name="deep-copy">
    <xsl:copy>
      <xsl:apply-templates select="*|@*|text()"/>
    </xsl:copy>
  </xsl:template>
  
  <xsl:template match="/xs:schema/xs:element">
    <xsl:if test="@name = $preservedGlobalElementNames"><xsl:call-template name="deep-copy" /></xsl:if>
  </xsl:template>
  <xsl:template match="/xs:schema/xs:complexType">
    <xsl:if test="@name = $preservedGlobalComplexTypeNames"><xsl:call-template name="deep-copy" /></xsl:if>
  </xsl:template>
  <xsl:template match="/xs:schema/xs:simpleType">
    <xsl:if test="@name = $preservedGlobalSimpleTypeNames"><xsl:call-template name="deep-copy" /></xsl:if>
  </xsl:template>
  <xsl:template match="@*|node()">
    <xsl:call-template name="deep-copy" />
  </xsl:template>
  
</xsl:stylesheet>