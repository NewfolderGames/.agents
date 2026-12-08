---
name: new::rscss
description: >-
  RSCSS stylesheet conventions (components, `>` elements, `-` variants,
  layouts, `_` helpers): read before editing CSS or SCSS when requested or when
  the repo uses RSCSS.
---

# RSCSS Conventions

Check the repo's existing styling system first. Do not apply RSCSS in codebases using Tailwind, CSS Modules, BEM, or CSS-in-JS unless asked to migrate.

## Core Rules
1. Name self-contained components with two or more kebab-case words (`.search-form`, `.article-card`, `.alert-box`), appending `-box`, `-card`, `-block`, `-button`, or `-span` if a concept is one word.
2. Name internal elements with one word (`.title`, `.count`) and select them with the direct child combinator (`> .title`, not descendant `.title` or tag `> h3`) to stop style bleed into nested components.
3. Prefix component and element variants with a leading dash (`&.-featured`, `> .title.-large`) and attach the modifier class directly on that node.
4. Never style a nested child component's internals from a parent stylesheet (avoid `.article-card > .vote-box > .up`). Define a variant on the child (`.vote-box.-highlight > .up`) and apply it in markup.
5. Keep external layout properties (`position`, offsets, `margin`, `float`, and explicit `width`/`height` except fixed avatars/logos) off root components; size and place children from a parent Grid or Flexbox layout. Keep one component per file (`styles/components/<name>.scss`) and stay one nesting level deep (`> .description > .icon` flat).
6. Prefix rare single-property utility overrides with `_` (`._unmargin`, `._center`) in one `helpers` file using `!important`. Prefer Sass `@use` / `@forward` over deprecated `@import` globs and chained `@extend`.

## Pattern Example

```html
<section class="article-list">
  <article class="article-card -featured">
    <div class="vote-box -highlight">
      <button class="up" type="button">Up</button>
      <span class="count">4</span>
    </div>
    <h3 class="title -large">Article Title</h3>
    <p class="count">3 comments</p>
  </article>
</section>
```

```scss
.article-list {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1.5rem;

  > .article-card { min-width: 0; }
}

.article-card {
  > .title { /* direct child element */ }
  > .title.-large { /* element variant */ }
  > .count { /* never bleeds into .vote-box > .count */ }
  &.-featured { /* component variant */ }
}

.vote-box {
  > .up { /* base style */ }
  > .count { /* scoped to .vote-box */ }
  &.-highlight > .up { /* parent-applied variant */ }
}
```
