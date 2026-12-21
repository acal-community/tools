"""acal-pdp: an ACAL 1.0 policy decision point (ACAL Core, CSD-02).

It evaluates one request against one policy or bundle and returns the ACAL Response
(Section 8.15). Everything it implements follows the published text; where the text leaves a
choice open, the choice is named in README.md ("Readings") and, where it is cheap, configurable.
"""

__version__ = "0.4.0.dev0"

# The version of the JSON object acal-evaluate prints. It changes only when a field is removed
# or changes meaning; a field may be added without changing it.
OUTPUT_FORMAT_VERSION = 1
