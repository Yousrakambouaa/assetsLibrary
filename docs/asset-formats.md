# Asset formats

ARCA supports common ZIP and RAR asset packs, native `.unitypackage` archives and archived or authorized local Unity projects.

Import validation is bounded and unsafe or encrypted archives are rejected.
SHA-256 fingerprints identify duplicate physical files across packages and projects.
Serialized Unity metadata and GUID sidecars provide dependency discovery where the relevant files are available.

Preview coverage depends on asset type and available dependencies. Images, audio, fonts, models and some Unity-generated previews can be rendered or exposed without executing package code.
Dynamic C# behavior, runtime-loaded references and external shader or package dependencies are not guaranteed to be captured.
