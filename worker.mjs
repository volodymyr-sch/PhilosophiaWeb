export default {
  async fetch(request, env) {
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Method Not Allowed', { status: 405 });
    }

    const url = new URL(request.url);
    const { pathname } = url;

    if (pathname.endsWith('/')) {
      const indexUrl = new URL(url);
      indexUrl.pathname = `${pathname}index.html`;
      const res = await env.ASSETS.fetch(new Request(indexUrl, request));
      if (res.status !== 404) return res;
      return new Response('Not Found', { status: 404 });
    }

    const lastSegment = pathname.slice(pathname.lastIndexOf('/') + 1);
    if (!lastSegment.includes('.')) {
      const htmlUrl = new URL(url);
      htmlUrl.pathname = `${pathname}.html`;
      const htmlRes = await env.ASSETS.fetch(new Request(htmlUrl, request));
      if (htmlRes.status !== 404) return htmlRes;

      const dirIndexUrl = new URL(url);
      dirIndexUrl.pathname = `${pathname}/index.html`;
      const dirRes = await env.ASSETS.fetch(new Request(dirIndexUrl, request));
      if (dirRes.status !== 404) {
        const redirectUrl = new URL(url);
        redirectUrl.pathname = `${pathname}/`;
        return Response.redirect(redirectUrl.toString(), 301);
      }
    }

    return new Response('Not Found', { status: 404 });
  },
};
