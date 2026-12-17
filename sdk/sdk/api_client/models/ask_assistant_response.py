from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar
from uuid import UUID

from attrs import define as _attrs_define
from attrs import field as _attrs_field

if TYPE_CHECKING:
    from ..models.assistant_link import AssistantLink


T = TypeVar("T", bound="AskAssistantResponse")


@_attrs_define
class AskAssistantResponse:
    """
    Attributes:
        id (UUID):
        answer (str):
        links (list[AssistantLink]):
    """

    id: UUID
    answer: str
    links: list[AssistantLink]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        id = str(self.id)

        answer = self.answer

        links = []
        for links_item_data in self.links:
            links_item = links_item_data.to_dict()
            links.append(links_item)

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "id": id,
                "answer": answer,
                "links": links,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.assistant_link import AssistantLink  # noqa: PLC0415

        d = dict(src_dict)
        id = UUID(d.pop("id"))

        answer = d.pop("answer")

        links = []
        _links = d.pop("links")
        for links_item_data in _links:
            links_item = AssistantLink.from_dict(links_item_data)

            links.append(links_item)

        ask_assistant_response = cls(
            id=id,
            answer=answer,
            links=links,
        )

        ask_assistant_response.additional_properties = d
        return ask_assistant_response

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
