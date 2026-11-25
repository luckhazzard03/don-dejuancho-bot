from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.address import Address
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.base_mapper import BaseMapper
from app.models.customer import Customer as CustomerModel
from app.models.customer import CustomerAddress as CustomerAddressModel


class CustomerMapper(BaseMapper[Customer, CustomerModel]):
    """Transformacion entre cliente y modelo ORM."""

    def to_domain(self, model: CustomerModel) -> Customer:
        return Customer(
            id=model.id,
            restaurant_id=model.restaurant_id,
            phone=PhoneNumber(model.phone),
            full_name=model.full_name,
            email=model.email,
            active=model.active,
        )

    def to_model(self, entity: Customer) -> CustomerModel:
        model = CustomerModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Customer,
        model: CustomerModel,
    ) -> CustomerModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del cliente no coincide.")

        model.phone = entity.phone.value
        model.full_name = entity.full_name
        model.email = entity.email
        model.active = entity.active

        return model


class CustomerAddressMapper(BaseMapper[CustomerAddress, CustomerAddressModel]):
    """Transformacion de direcciones de clientes."""

    def to_domain(
        self,
        model: CustomerAddressModel,
    ) -> CustomerAddress:
        return CustomerAddress(
            id=model.id,
            restaurant_id=model.restaurant_id,
            customer_id=model.customer_id,
            address=Address(
                address=model.address,
                neighborhood=model.neighborhood,
                city=model.city,
                instructions=model.instructions,
            ),
            label=model.label,
            is_default=model.is_default,
            active=model.active,
        )

    def to_model(
        self,
        entity: CustomerAddress,
    ) -> CustomerAddressModel:
        model = CustomerAddressModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            customer_id=entity.customer_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: CustomerAddress,
        model: CustomerAddressModel,
    ) -> CustomerAddressModel:
        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.customer_id != model.customer_id
        ):
            raise ValidationError("La identidad de la direccion no coincide.")

        model.address = entity.address.address
        model.neighborhood = entity.address.neighborhood
        model.city = entity.address.city
        model.instructions = entity.address.instructions
        model.label = entity.label
        model.is_default = entity.is_default
        model.active = entity.active

        return model
