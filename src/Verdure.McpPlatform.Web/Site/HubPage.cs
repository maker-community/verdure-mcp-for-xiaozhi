using Microsoft.AspNetCore.Http;
namespace Verdure.McpPlatform.Web.Site;

using System.Security.Claims;
using Microsoft.AspNetCore.Components;

public abstract class HubPage : ComponentBase
{
    [CascadingParameter] public HttpContext Http { get; set; } = default!;
    protected ClaimsPrincipal Principal => Http.User;
    protected bool SignedIn => Principal.Identity?.IsAuthenticated == true;
    protected bool Admin => Principal.IsInRole("Admin");
    protected string Subject => Principal.FindFirstValue(ClaimTypes.NameIdentifier)
        ?? Principal.FindFirstValue("sub") ?? throw new UnauthorizedAccessException();
    protected bool English => Http.Request.Cookies["hub.language"] == "en-US";
    protected string Language => English ? "en-US" : "zh-CN";
    protected string Theme => Http.Request.Cookies["hub.theme"] switch
    {
        "light" => "light", "dark" => "dark", _ => "auto"
    };
    protected string T(string zh, string en) => English ? en : zh;
    protected string Query(string key) => Http.Request.Query[key].ToString();
    protected static string E(string? value) => Uri.EscapeDataString(value ?? "");
    protected Verdure.McpPlatform.Contracts.Models.PagedRequest Paging => new()
    {
        Page = int.TryParse(Query("page"), out var page) ? Math.Clamp(page, 1, 1000000) : 1,
        PageSize = 12,
        SearchTerm = Query("q").Trim(),
        SortBy = Query("sort") switch
        {
            "name" => "Name", "status" => "Status", "address" => "Address",
            "updated" => "UpdatedAt", _ => "CreatedAt"
        },
        SortOrder = Query("order") == "asc" ? "asc" : "desc"
    };
    protected void Missing() => Http.Response.StatusCode = StatusCodes.Status404NotFound;
    protected string Current => Http.Request.Path + Http.Request.QueryString;
    protected const string Repo = "https://github.com/maker-community/verdure-mcp-for-xiaozhi";
}
