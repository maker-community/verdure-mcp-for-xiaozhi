using Microsoft.AspNetCore.Antiforgery;

namespace Verdure.McpPlatform.Api.Extensions;

internal static class Website
{
    public static void AddWebsite(this WebApplicationBuilder builder)
    {
        builder.Services.AddRazorComponents();
        builder.Services.AddMemoryCache();
        builder.AddSiteIdentity();
        builder.Services.AddScoped<WebsiteActions>();
        builder.Services.AddAntiforgery(o => o.Cookie.Name = "Verdure.Hub.Anti");
    }

    public static void MapWebsite(this WebApplication app)
    {
        app.MapIdentity();
        app.MapGet("/connection-status", async (HttpContext http, Services.IIdentityService identity,
            Application.Services.IWorkspaceQueries connections) =>
        {
            var request = new Contracts.Models.PagedRequest
            {
                Page = int.TryParse(http.Request.Query["page"], out var n) ? Math.Clamp(n, 1, 1000000) : 1,
                PageSize = 12, SearchTerm = http.Request.Query["q"].ToString().Trim(), SortBy = http.Request.Query["sort"].ToString() switch
                {
                    "name" => "Name", "status" => "Status", "address" => "Address", _ => "CreatedAt"
                },
                SortOrder = http.Request.Query["order"] == "asc" ? "asc" : "desc"
            };
            var data = await connections.DevicesAsync(identity.GetUserIdentity(), request, http.RequestAborted);
            return Results.Ok(data.Items.ToDictionary(c => c.Id,
                c => !c.IsEnabled ? "Disabled" : c.IsConnected ? "Online" : "Offline"));
        }).WithMetadata(new SiteIdentity.WebsiteEndpoint()).RequireAuthorization();
        app.MapPost("/actions/{operation}", (string operation, HttpContext ctx, WebsiteActions actions) =>
            actions.SubmitAsync(ctx, operation)).WithMetadata(new SiteIdentity.WebsiteEndpoint()).RequireAuthorization();
        app.MapRazorComponents<global::Verdure.McpPlatform.Web.Site.HubApp>().WithMetadata(new SiteIdentity.WebsiteEndpoint());
        app.MapPost("/preferences", async (HttpContext http, IAntiforgery anti) =>
        {
            if (!await anti.IsRequestValidAsync(http)) return Results.BadRequest();
            var form = await http.Request.ReadFormAsync();
            var options = new CookieOptions
            {
                HttpOnly = true, Secure = http.Request.IsHttps, SameSite = SameSiteMode.Lax,
                MaxAge = TimeSpan.FromDays(365), Path = "/", IsEssential = true
            };
            if (form["theme"].ToString() is "auto" or "light" or "dark")
                http.Response.Cookies.Append("hub.theme", form["theme"].ToString(), options);
            if (form["language"].ToString() is "zh-CN" or "en-US")
                http.Response.Cookies.Append("hub.language", form["language"].ToString(), options);
            return Results.LocalRedirect(Local(form["back"].ToString()));
        }).WithMetadata(new SiteIdentity.WebsiteEndpoint());
    }

    internal static string Local(string? path) =>
        !string.IsNullOrEmpty(path) && path.StartsWith('/') && !path.StartsWith("//")
        && !path.Contains('\\') && !path.Any(char.IsControl) ? path : "/";
}
