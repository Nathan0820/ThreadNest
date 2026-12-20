"""S6-03: the operators' audit log of hide and un-hide decisions."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from .posts import page_of, page_params

router = APIRouter(prefix="/moderation", tags=["Moderation"])


@router.get("/actions", response_model=schemas.ModerationPage)
def list_actions(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    if not user.is_operator:
        # 404, not 403: members can't tell the log exists.
        raise HTTPException(status_code=404, detail="Not found")
    query = db.query(models.ModerationAction).options(
        joinedload(models.ModerationAction.operator),
        joinedload(models.ModerationAction.post).joinedload(models.Post.author),
    )
    result = page_of(query, *page, model=models.ModerationAction)

    def item(row):
        # A post its author has since moved to drafts is private again, so its title is withheld.
        post = row.post if row.post is not None and row.post.published else None
        return {
            "id": row.id,
            "action": row.action,
            "reason": row.reason,
            "created_at": row.created_at,
            "operator_username": row.operator.username if row.operator else None,
            "post_id": row.post_id,
            "post_title": post.title if post else None,
            "post_author_username": post.author_username if post else None,
            "post_hidden": bool(post and post.hidden),
        }

    result["items"] = [item(row) for row in result["items"]]
    return result
