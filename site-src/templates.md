---
title: "Write a blueprint"
doc_status: draft
---

# Write a blueprint

This page is for anyone writing a new platform or use-case blueprint.

To propose a use case, [open an issue](https://github.com/open-experiments/open-telco-harness/issues/new) that names the operator problem and the OTel model slots it needs. To add a blueprint, [open a pull request](https://github.com/open-experiments/open-telco-harness/pulls) with a page built from a template below.

Every page passes the structural linter, Vale, and a clarity review before it publishes. The [style guide](framework/style-guide.md) sets the page shape and writing rules. The [review checklist](framework/review-checklist.md) lists the checks.

Copy the raw template from the repository and fill in each section.

## Platform blueprint template

````markdown
--8<-- "platform-blueprint.md"
````

## Use-case recipe template

A recipe is the full use-case page, with a diagram, a worked example, the Data path and build section, and deploy steps.

````markdown
--8<-- "use-case-blueprint.md"
````

## Use-case catalog-entry template

A catalog entry is the short page. It fills every section, including the Data path and build section, and lists what you must add before production.

````markdown
--8<-- "use-case-entry.md"
````

## Reference page template

````markdown
--8<-- "reference-page.md"
````
